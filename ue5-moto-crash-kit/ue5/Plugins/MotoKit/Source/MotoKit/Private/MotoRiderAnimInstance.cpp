#include "MotoRiderAnimInstance.h"
#include "MotoRiderComponent.h"

#include "AnimationRuntime.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/MeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"

DECLARE_CYCLE_STAT(TEXT("Moto AnimInstance Update (IK targets + traces)"), STAT_MotoAnimUpdate, STATGROUP_MotoKit);

void UMotoRiderAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();

	USkeletalMeshComponent* Mesh = GetSkelMeshComponent();
	AActor* Owner = Mesh ? Mesh->GetOwner() : nullptr;
	Rider = Owner ? Owner->FindComponentByClass<UMotoRiderComponent>() : nullptr;
	FootParams = FCollisionQueryParams(SCENE_QUERY_STAT(MotoFootTrace), false, Owner);
	bFootTargetsValid = false;

	// Ankle height = foot bone height in the reference pose (UE5 Mannequin ref pose stands on Z = 0).
	AnkleHeight = 8.f;
	if (Mesh && Mesh->GetSkeletalMeshAsset())
	{
		const FReferenceSkeleton& Ref = Mesh->GetSkeletalMeshAsset()->GetRefSkeleton();
		const int32 Index = Ref.FindBoneIndex(FootLeftBone);
		if (Index != INDEX_NONE)
		{
			const float Measured = FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, Index).GetLocation().Z;
			if (Measured > 1.f && Measured < 40.f)
			{
				AnkleHeight = Measured;
			}
		}
	}
	if (AnkleHeightOverride > 0.f)
	{
		AnkleHeight = AnkleHeightOverride;
	}
}

FVector UMotoRiderAnimInstance::SocketCS(UMeshComponent* Bike, FName Socket, const FTransform& ComponentXf, const FVector& Fallback) const
{
	if (Bike && Bike->DoesSocketExist(Socket))
	{
		return ComponentXf.InverseTransformPosition(Bike->GetSocketLocation(Socket));
	}
	return Fallback;
}

FVector UMotoRiderAnimInstance::SeatDeltaCS(const UMotoRiderComponent& R, UMeshComponent* Bike, const FTransform& ComponentXf) const
{
	const AActor* Owner = GetOwningActor();
	if (!Bike || !Owner || !Bike->DoesSocketExist(R.SeatSocket))
	{
		return FVector::ZeroVector;
	}
	// The clip's seated pelvis, expressed from the mesh origin (= root bone = RiderRoot while mounted) along the
	// actor axes (= RiderRoot socket axes while mounted, upright yaw frame once the rider is off the bike).
	const FVector& Ref = R.SeatPelvisReferenceCm;
	const FVector ExpectedWS = ComponentXf.GetLocation()
		+ Owner->GetActorForwardVector() * Ref.X + Owner->GetActorRightVector() * Ref.Y + Owner->GetActorUpVector() * Ref.Z;
	return ComponentXf.InverseTransformVectorNoScale(Bike->GetSocketLocation(R.SeatSocket) - ExpectedWS);
}

void UMotoRiderAnimInstance::TraceFoot(FName Bone, UMeshComponent* Bike, const FTransform& ComponentXf, float Dt, FVector& InOutTarget, FVector& InOutNormal) const
{
	USkeletalMeshComponent* Mesh = GetSkelMeshComponent();
	const UWorld* World = GetWorld();
	if (!Mesh || !World)
	{
		return;
	}
	// Last frame's final foot. Only its XY positions the ray; start/end straddle it so Z never feeds back.
	const FVector Foot = Mesh->GetSocketLocation(Bone);
	const FVector Start = Foot + FVector(0.f, 0.f, FootTraceAbove);
	const FVector End = Foot - FVector(0.f, 0.f, FootTraceBelow);

	FHitResult Hit;
	// Bike first (cheap: one component, its physics-asset bodies), then the world (road, kerb).
	bool bHit = Bike && Bike->LineTraceComponent(Hit, Start, End, FootParams);
	if (!bHit)
	{
		bHit = World->LineTraceSingleByChannel(Hit, Start, End, FootTraceChannel, FootParams);
	}

	FVector TargetWS = Foot;
	FVector NormalWS = FVector::UpVector;
	if (bHit)
	{
		NormalWS = Hit.ImpactNormal;
		// Ankle sits AnkleHeight above the plane, measured along the normal; on a slope that is h / n.z vertically.
		TargetWS = Hit.ImpactPoint + FVector(0.f, 0.f, AnkleHeight / FMath::Max(NormalWS.Z, 0.5f));
	}

	const FVector TargetCS = ComponentXf.InverseTransformPosition(TargetWS);
	const FVector NormalCS = ComponentXf.InverseTransformVectorNoScale(NormalWS);
	if (!bFootTargetsValid)
	{
		InOutTarget = TargetCS;
		InOutNormal = NormalCS;
		return;
	}
	InOutTarget = FMath::VInterpTo(InOutTarget, TargetCS, Dt, FootTargetInterpSpeed);
	InOutNormal = FMath::VInterpTo(InOutNormal, NormalCS, Dt, FootTargetInterpSpeed).GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
}

void UMotoRiderAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	SCOPE_CYCLE_COUNTER(STAT_MotoAnimUpdate);

	UMotoRiderComponent* R = Rider.Get();
	USkeletalMeshComponent* Mesh = GetSkelMeshComponent();
	if (!R || !Mesh)
	{
		MotoState = EMotoRiderState::Grounded;
		bGrounded = true;
		bMounted = bTipping = bStandingUpOnBike = bReacting = bRagdoll = false;
		SurfaceIKNodeAlpha = 0.f;
		return;
	}
	const float Dt = FMath::Max(DeltaSeconds, 1.e-4f);

	MotoState = R->GetRiderState();
	bMounted = MotoState == EMotoRiderState::Mounted;
	bTipping = MotoState == EMotoRiderState::TipCrouch;
	bStandingUpOnBike = MotoState == EMotoRiderState::StandOnBike;
	bReacting = MotoState == EMotoRiderState::ReactionIdle;
	bRagdoll = MotoState == EMotoRiderState::Ragdoll;
	bGrounded = MotoState == EMotoRiderState::Grounded;
	bTipMirror = R->IsTipMirrored();
	RagdollSnapshotAlpha = R->GetRagdollSnapshotAlpha();

	Lean = R->GetLean();
	// Ride clip frames 105..180 sweep lean +1 → -1 linearly (Blender generator), i.e. 1.75 s .. 3.0 s.
	RideLeanTime = 1.75f + 0.625f * (1.f - Lean);

	const FTransform& CXf = Mesh->GetComponentTransform();
	UMeshComponent* Bike = R->GetBikeMesh();
	PelvisOffset = CXf.InverseTransformVectorNoScale(R->GetPelvisOffsetWorld());

	const FVector FootL = CXf.InverseTransformPosition(Mesh->GetSocketLocation(FootLeftBone));
	const FVector FootR = CXf.InverseTransformPosition(Mesh->GetSocketLocation(FootRightBone));

	switch (MotoState)
	{
	case EMotoRiderState::Mounted:
	{
		HandTargetL = SocketCS(Bike, R->GripLeftSocket, CXf, HandTargetL);
		HandTargetR = SocketCS(Bike, R->GripRightSocket, CXf, HandTargetR);
		FootTargetL = SocketCS(Bike, R->PegLeftSocket, CXf, FootL);
		FootTargetR = SocketCS(Bike, R->PegRightSocket, CXf, FootR);
		// The component rolls with the bike, so component up IS the peg up: no extra foot tilt.
		FootNormalL = FootNormalR = FVector::UpVector;
		FootLockXY = 1.f;
		PelvisLockDelta = SeatDeltaCS(*R, Bike, CXf);
		FootIKOverride = 0.f;
		bFootTargetsValid = false; // re-seed the trace filter when the tip starts
		break;
	}
	case EMotoRiderState::TipCrouch:
	{
		// Hands/pelvis keep tracking the falling grips/seat while the curves fade them out (HandIK 1→0 in 0.22 s,
		// PelvisLock 1→0.6→0), so the release is continuous with the bike's motion.
		HandTargetL = SocketCS(Bike, R->GripLeftSocket, CXf, HandTargetL);
		HandTargetR = SocketCS(Bike, R->GripRightSocket, CXf, HandTargetR);
		PelvisLockDelta = SeatDeltaCS(*R, Bike, CXf);
		const FVector PegL = SocketCS(Bike, R->PegLeftSocket, CXf, FootL);
		const FVector PegR = SocketCS(Bike, R->PegRightSocket, CXf, FootR);
		TraceFoot(FootLeftBone, Bike, CXf, Dt, FootTargetL, FootNormalL);
		TraceFoot(FootRightBone, Bike, CXf, Dt, FootTargetR, FootNormalR);
		bFootTargetsValid = true;
		// Feet leave the pegs over the first 0.4 s, then follow the surface.
		FootLockXY = 1.f - FMath::SmoothStep(0.f, 0.4f, R->GetStateTime());
		FootTargetL = FMath::Lerp(FootTargetL, PegL, FootLockXY);
		FootTargetR = FMath::Lerp(FootTargetR, PegR, FootLockXY);
		FootIKOverride = 0.f;
		break;
	}
	case EMotoRiderState::StandOnBike:
	case EMotoRiderState::ReactionIdle:
	{
		TraceFoot(FootLeftBone, Bike, CXf, Dt, FootTargetL, FootNormalL);
		TraceFoot(FootRightBone, Bike, CXf, Dt, FootTargetR, FootNormalR);
		bFootTargetsValid = true;
		FootLockXY = 0.f;
		FootIKOverride = 0.f; // the clips carry FootIK_Alpha = 1
		break;
	}
	case EMotoRiderState::Grounded:
	{
		// After the reaction the player may still be standing on the downed bike: keep feet on its surface.
		bool bOnBike = false;
		if (const ACharacter* C = Cast<ACharacter>(Mesh->GetOwner()))
		{
			const UCharacterMovementComponent* Move = C->GetCharacterMovement();
			bOnBike = Move && Bike && Move->CurrentFloor.bBlockingHit && Move->CurrentFloor.HitResult.GetComponent() == Bike;
		}
		FootIKOverride = FMath::FInterpConstantTo(FootIKOverride, bOnBike ? 1.f : 0.f, Dt, FootIKOverrideFadeSpeed);
		if (FootIKOverride > 0.f)
		{
			TraceFoot(FootLeftBone, Bike, CXf, Dt, FootTargetL, FootNormalL);
			TraceFoot(FootRightBone, Bike, CXf, Dt, FootTargetR, FootNormalR);
			bFootTargetsValid = true;
		}
		else
		{
			bFootTargetsValid = false;
		}
		FootLockXY = 0.f;
		break;
	}
	default: // Ragdoll: the anim pose is only the physical-animation target
		FootIKOverride = 0.f;
		bFootTargetsValid = false;
		break;
	}

	const bool bNeedsRig = (MotoState != EMotoRiderState::Grounded && MotoState != EMotoRiderState::Ragdoll) || FootIKOverride > 0.f;
	SurfaceIKNodeAlpha = bNeedsRig ? 1.f : 0.f;
}
