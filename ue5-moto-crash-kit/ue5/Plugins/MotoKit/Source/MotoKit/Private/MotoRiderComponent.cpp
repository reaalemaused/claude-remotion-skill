#include "MotoRiderComponent.h"
#include "MotoCrashMonitorComponent.h"

#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/MeshComponent.h"
#include "PhysicsEngine/PhysicalAnimationComponent.h"
#include "Animation/AnimMontage.h"
#include "MotionWarpingComponent.h"
#include "Engine/World.h"

DECLARE_CYCLE_STAT(TEXT("Moto Rider Tick"), STAT_MotoRiderTick, STATGROUP_MotoKit);

const FName UMotoRiderComponent::RagdollSnapshotName(TEXT("MotoRagdoll"));

UMotoRiderComponent::UMotoRiderComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.bStartWithTickEnabled = true;
	// Runs before the character mesh ticks (prerequisite added in BeginPlay) so the AnimInstance reads this frame's values.
	PrimaryComponentTick.TickGroup = TG_PrePhysics;
}

// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// setup
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
void UMotoRiderComponent::BeginPlay()
{
	Super::BeginPlay();

	ACharacter* C = Cast<ACharacter>(GetOwner());
	Character = C;
	if (!C)
	{
		UE_LOG(LogMotoKit, Error, TEXT("MotoRiderComponent must be on an ACharacter (owner: %s)."), *GetNameSafe(GetOwner()));
		SetComponentTickEnabled(false);
		return;
	}

	SpringArm = C->FindComponentByClass<USpringArmComponent>();
	Camera = C->FindComponentByClass<UCameraComponent>();
	MotionWarping = C->FindComponentByClass<UMotionWarpingComponent>();
	if (!MotionWarping)
	{
		UE_LOG(LogMotoKit, Warning, TEXT("%s has no MotionWarping component: the stand-up will use raw root motion (no fit to the bike)."), *C->GetName());
	}

	PhysAnim = C->FindComponentByClass<UPhysicalAnimationComponent>();
	if (!PhysAnim)
	{
		// One allocation at BeginPlay, never per tick.
		PhysAnim = NewObject<UPhysicalAnimationComponent>(C, TEXT("MotoPhysicalAnimation"));
		PhysAnim->RegisterComponent();
	}
	PhysAnim->SetSkeletalMeshComponent(C->GetMesh());
	PhysAnim->SetStrengthMultiplyer(0.f);

	if (SpringArm)
	{
		GroundCamera.ArmLength = SpringArm->TargetArmLength;
		GroundCamera.LagSpeed = SpringArm->bEnableCameraLag ? SpringArm->CameraLagSpeed : 0.f;
		GroundCamera.RotationLagSpeed = SpringArm->bEnableCameraRotationLag ? SpringArm->CameraRotationLagSpeed : 0.f;
	}
	if (Camera)
	{
		GroundCamera.FieldOfView = Camera->FieldOfView;
		CameraBaseRelativeRotation = Camera->GetRelativeRotation();
	}

	GroundParams = FCollisionQueryParams(SCENE_QUERY_STAT(MotoRiderGround), false, C);
	BikeParams = FCollisionQueryParams(SCENE_QUERY_STAT(MotoRiderBike), false, C);

	RiseEndedDelegate.BindUObject(this, &UMotoRiderComponent::OnRiseMontageEnded);
	ReactionEndedDelegate.BindUObject(this, &UMotoRiderComponent::OnReactionMontageEnded);
	GetUpEndedDelegate.BindUObject(this, &UMotoRiderComponent::OnGetUpMontageEnded);

	// Our tick feeds the AnimInstance: make the mesh (and therefore the anim update) wait for it.
	if (USkeletalMeshComponent* Mesh = C->GetMesh())
	{
		Mesh->PrimaryComponentTick.AddPrerequisite(this, PrimaryComponentTick);
	}
}

UAnimInstance* UMotoRiderComponent::GetAnimInstance() const
{
	const ACharacter* C = Character.Get();
	return (C && C->GetMesh()) ? C->GetMesh()->GetAnimInstance() : nullptr;
}

float UMotoRiderComponent::CapsuleHalfHeight() const
{
	const ACharacter* C = Character.Get();
	return (C && C->GetCapsuleComponent()) ? C->GetCapsuleComponent()->GetScaledCapsuleHalfHeight() : 88.f;
}

void UMotoRiderComponent::SetCapsuleCollision(bool bEnable)
{
	ACharacter* C = Character.Get();
	UCapsuleComponent* Capsule = C ? C->GetCapsuleComponent() : nullptr;
	if (!Capsule)
	{
		return;
	}
	if (bEnable)
	{
		Capsule->SetCollisionEnabled(SavedCapsuleCollision);
	}
	else
	{
		if (Capsule->GetCollisionEnabled() != ECollisionEnabled::NoCollision)
		{
			SavedCapsuleCollision = Capsule->GetCollisionEnabled();
		}
		Capsule->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	}
}

FVector UMotoRiderComponent::BikeFlatForward() const
{
	const AActor* B = Bike.Get();
	FVector F = B ? B->GetActorForwardVector() : FVector::ForwardVector;
	F.Z = 0.f;
	return F.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
}

bool UMotoRiderComponent::TraceGround(const FVector& Around, FVector& OutGround) const
{
	const UWorld* World = GetWorld();
	if (!World)
	{
		return false;
	}
	FHitResult Hit;
	const FVector Start = Around + FVector(0.f, 0.f, 150.f);
	const FVector End = Around - FVector(0.f, 0.f, 400.f);
	if (World->LineTraceSingleByChannel(Hit, Start, End, GroundTraceChannel, GroundParams))
	{
		OutGround = Hit.ImpactPoint;
		return true;
	}
	return false;
}

void UMotoRiderComponent::EnterState(EMotoRiderState NewState)
{
	const EMotoRiderState Old = State;
	State = NewState;
	StateTime = 0.f;
	if (NewState != EMotoRiderState::Grounded)
	{
		ActiveGetUp = nullptr; // mounting (or anything else) ends a get-up; its montage is stopped by that path
	}
	if (Old != NewState)
	{
		OnRiderStateChanged.Broadcast(Old, NewState);
	}
}

// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// mount / dismount
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
bool UMotoRiderComponent::Mount(AActor* InBike)
{
	ACharacter* C = Character.Get();
	if (!C || !InBike || State == EMotoRiderState::Ragdoll || State == EMotoRiderState::Mounted)
	{
		return false;
	}

	UMeshComponent* FoundMesh = nullptr;
	TInlineComponentArray<UMeshComponent*> Meshes(InBike);
	for (UMeshComponent* M : Meshes)
	{
		if (M && M->DoesSocketExist(RiderRootSocket))
		{
			FoundMesh = M;
			break;
		}
	}
	if (!FoundMesh)
	{
		UE_LOG(LogMotoKit, Warning, TEXT("Mount failed: no mesh on %s has the socket '%s'."), *InBike->GetName(), *RiderRootSocket.ToString());
		return false;
	}

	// Remount straight out of a crash recovery: cancel it with an inertial blend.
	if (State != EMotoRiderState::Grounded)
	{
		GoGrounded(true);
	}

	Bike = InBike;
	BikeMesh = FoundMesh;
	Monitor = InBike->FindComponentByClass<UMotoCrashMonitorComponent>();

	// Rebuilt only on mount (allocation happens here, never per tick).
	GroundParams = FCollisionQueryParams(SCENE_QUERY_STAT(MotoRiderGround), false, C);
	GroundParams.AddIgnoredActor(InBike);

	UCharacterMovementComponent* Move = C->GetCharacterMovement();
	Move->StopMovementImmediately();
	Move->DisableMovement();
	SetCapsuleCollision(false);

	bSavedUseControllerYaw = C->bUseControllerRotationYaw;
	C->bUseControllerRotationYaw = false;

	C->AttachToComponent(FoundMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, RiderRootSocket);
	// Capsule centre sits half a capsule above the root bone (standard Character mesh offset).
	C->SetActorRelativeLocation(FVector(0.f, 0.f, CapsuleHalfHeight()));
	C->SetActorRelativeRotation(FRotator::ZeroRotator);

	if (UMotoCrashMonitorComponent* M = Monitor.Get())
	{
		M->OnCrash.AddUniqueDynamic(this, &UMotoRiderComponent::ApplyCrash);
		M->SetArmed(true, C);
	}

	LeanSmoothed = 0.f;
	SuspensionPos = 0.f;
	SuspensionVel = 0.f;
	bTipMirror = false;
	EnterState(EMotoRiderState::Mounted);
	return true;
}

void UMotoRiderComponent::Dismount()
{
	ACharacter* C = Character.Get();
	if (!C || State != EMotoRiderState::Mounted)
	{
		return;
	}
	if (UMotoCrashMonitorComponent* M = Monitor.Get())
	{
		M->SetArmed(false);
	}
	const FVector Fwd = BikeFlatForward();
	const FVector Right = FVector::CrossProduct(FVector::UpVector, Fwd);
	UMeshComponent* BM = BikeMesh.Get();
	const FVector Root = BM ? BM->GetSocketLocation(RiderRootSocket) : C->GetActorLocation();

	C->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	const FVector Loc = Root + Fwd * DismountOffset.X + Right * DismountOffset.Y + FVector(0.f, 0.f, DismountOffset.Z + CapsuleHalfHeight());
	C->SetActorLocationAndRotation(Loc, FRotator(0.f, Fwd.Rotation().Yaw, 0.f), false, nullptr, ETeleportType::TeleportPhysics);
	GoGrounded(false);
}

// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// input (called from the character's Enhanced Input handlers — same frame, before CharacterMovement ticks)
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
bool UMotoRiderComponent::CanInterrupt() const
{
	switch (State)
	{
	case EMotoRiderState::StandOnBike:
	case EMotoRiderState::ReactionIdle:
		return true;
	case EMotoRiderState::TipCrouch:
		return StateTime >= InterruptibleAfterTipSeconds;
	default:
		return false;
	}
}

bool UMotoRiderComponent::BlocksLocomotionInput() const
{
	return State == EMotoRiderState::Mounted || State == EMotoRiderState::Ragdoll
		|| (State == EMotoRiderState::TipCrouch && StateTime < InterruptibleAfterTipSeconds)
		|| GetUpBlocksInput();
}

bool UMotoRiderComponent::GetUpBlocksInput() const
{
	return ActiveGetUp != nullptr && GetUpTime < GetUpLength * GetUpInterruptibleFraction;
}

void UMotoRiderComponent::NotifyMoveInput(FVector2D MoveAxis)
{
	if (MoveAxis.SizeSquared() <= MoveInputDeadzone * MoveInputDeadzone)
	{
		return;
	}
	if (CanInterrupt())
	{
		GoGrounded(true);
	}
	else if (ActiveGetUp && !GetUpBlocksInput())
	{
		CancelGetUp();
	}
}

bool UMotoRiderComponent::NotifyJumpPressed()
{
	if (CanInterrupt())
	{
		GoGrounded(true);
	}
	else if (ActiveGetUp)
	{
		if (GetUpBlocksInput())
		{
			return false;
		}
		CancelGetUp();
	}
	return State == EMotoRiderState::Grounded;
}

void UMotoRiderComponent::CancelGetUp()
{
	UAnimMontage* GetUp = ActiveGetUp;
	ActiveGetUp = nullptr; // first: the ended callback fired by the stop below must find nothing to do
	if (UAnimInstance* AI = GetAnimInstance())
	{
		FMontageBlendSettings Blend;
		Blend.Blend.BlendTime = InterruptBlendSeconds;
		Blend.BlendMode = EMontageBlendMode::Inertialization;
		AI->Montage_StopWithBlendSettings(Blend, GetUp);
	}
}

void UMotoRiderComponent::OnGetUpMontageEnded(UAnimMontage* Montage, bool bInterrupted)
{
	if (Montage == ActiveGetUp)
	{
		ActiveGetUp = nullptr;
	}
}

// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// crash entry
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
void UMotoRiderComponent::ApplyCrash(EMotoCrashType CrashType, float SpeedMph, FVector BikeVelocity, bool bFellToLeft)
{
	if (State != EMotoRiderState::Mounted)
	{
		return;
	}
	ShakeAmplitude = FMath::Min(ImpactShakeMaxDeg, 0.4f + SpeedMph * ImpactShakeDegPerMph);
	ShakeTime = 0.f;

	if (CrashType == EMotoCrashType::LowSpeedTip)
	{
		BeginTip(bFellToLeft);
	}
	else
	{
		BeginRagdoll(BikeVelocity);
	}
}

// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// low-speed pipeline: tip → crouch → rise → reaction
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
void UMotoRiderComponent::BeginTip(bool bFellToLeft)
{
	ACharacter* C = Character.Get();
	if (!C)
	{
		return;
	}
	// Clips are authored for a fall to the rider's LEFT; a right fall is mirrored in the AnimGraph.
	bTipMirror = !bFellToLeft;

	C->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	C->SetActorRotation(FRotator(0.f, BikeFlatForward().Rotation().Yaw, 0.f), ETeleportType::TeleportPhysics);
	// CharacterMovement stays MOVE_None and the capsule stays non-colliding: TickTip places the rider every frame.
	EnterState(EMotoRiderState::TipCrouch);
}

void UMotoRiderComponent::TickTip(float Dt)
{
	ACharacter* C = Character.Get();
	const AActor* B = Bike.Get();
	UMeshComponent* BM = BikeMesh.Get();
	if (!C || !B || !BM)
	{
		GoGrounded(false);
		return;
	}

	const FVector Fwd = BikeFlatForward();
	const FVector Right = FVector::CrossProduct(FVector::UpVector, Fwd);
	const FVector Anchor = BM->DoesSocketExist(TipAnchorSocket) ? BM->GetSocketLocation(TipAnchorSocket) : B->GetActorLocation();
	// Left fall: the bike lies to the rider's left, so the rider ends on the bike's right (its high side).
	const float Side = bTipMirror ? -1.f : 1.f;

	FVector Target = Anchor + Right * (TipSideOffsetCm * Side) + Fwd * TipForwardOffsetCm;
	const FVector Current = C->GetActorLocation();
	FVector Ground;
	Target.Z = TraceGround(Target, Ground) ? Ground.Z + CapsuleHalfHeight() : Current.Z;

	// Coming off the seat: follow softly first, then lock on as the crouch settles.
	const float Follow = TipFollowSpeed * FMath::Clamp(StateTime / 0.35f, 0.15f, 1.f);
	const FVector NewLoc = FMath::VInterpTo(Current, Target, Dt, Follow);
	const FRotator NewRot = FMath::RInterpTo(C->GetActorRotation(), FRotator(0.f, Fwd.Rotation().Yaw, 0.f), Dt, 6.f);
	C->SetActorLocationAndRotation(NewLoc, NewRot, false, nullptr, ETeleportType::None);

	const float BikeSpeed = Monitor.IsValid() ? Monitor->GetSpeedCms() : B->GetVelocity().Size();
	if (StateTime >= TipClipSeconds && (BikeSpeed < BikeRestSpeedCms || StateTime >= TipMaxWaitSeconds))
	{
		BeginRise();
	}
}

void UMotoRiderComponent::BeginRise()
{
	ACharacter* C = Character.Get();
	UAnimInstance* AI = GetAnimInstance();
	UMeshComponent* BM = BikeMesh.Get();
	if (!C || !AI || !RiseMontage)
	{
		GoGrounded(false);
		return;
	}

	const FVector Fwd = C->GetActorForwardVector();
	const FVector Right = C->GetActorRightVector();
	// The bike is on the rider's LEFT after a left fall (mirrored: right).
	const float Side = bTipMirror ? 1.f : -1.f;
	const FVector Feet = C->GetActorLocation() - FVector(0.f, 0.f, CapsuleHalfHeight());
	const FVector Probe = Feet + Fwd * RiseForwardCm + Right * (RiseLateralCm * Side);

	FVector TargetLoc = Probe + FVector(0.f, 0.f, RiseNominalHeightCm);
	FHitResult Hit;
	if (BM && BM->LineTraceComponent(Hit, Probe + FVector(0.f, 0.f, 150.f), Probe - FVector(0.f, 0.f, 30.f), BikeParams))
	{
		TargetLoc = Hit.ImpactPoint; // root lands exactly on the flank surface
	}

	if (MotionWarping)
	{
		MotionWarping->AddOrUpdateWarpTargetFromLocationAndRotation(WarpTargetName, TargetLoc, C->GetActorRotation());
	}

	// Flying: root-motion Z is applied (Walking would discard it). Capsule stays non-colliding for the climb.
	C->GetCharacterMovement()->SetMovementMode(MOVE_Flying);

	AI->Montage_Play(RiseMontage, 1.f, EMontagePlayReturnType::MontageLength, 0.f, true);
	AI->Montage_SetEndDelegate(RiseEndedDelegate, RiseMontage);
	EnterState(EMotoRiderState::StandOnBike);
}

void UMotoRiderComponent::OnRiseMontageEnded(UAnimMontage* Montage, bool bInterrupted)
{
	if (bInterrupted || State != EMotoRiderState::StandOnBike)
	{
		return;
	}
	BeginReaction();
}

void UMotoRiderComponent::BeginReaction()
{
	ACharacter* C = Character.Get();
	UAnimInstance* AI = GetAnimInstance();
	if (!C)
	{
		return;
	}
	// Standing still on the bike flank: no movement simulation until the player moves or the reaction ends.
	C->GetCharacterMovement()->StopMovementImmediately();
	C->GetCharacterMovement()->DisableMovement();

	if (AI && ReactionMontage)
	{
		EnterState(EMotoRiderState::ReactionIdle);
		AI->Montage_Play(ReactionMontage, 1.f, EMontagePlayReturnType::MontageLength, 0.f, false);
		AI->Montage_SetEndDelegate(ReactionEndedDelegate, ReactionMontage);
	}
	else
	{
		GoGrounded(false);
	}
}

void UMotoRiderComponent::OnReactionMontageEnded(UAnimMontage* Montage, bool bInterrupted)
{
	if (!bInterrupted && State == EMotoRiderState::ReactionIdle)
	{
		GoGrounded(false);
	}
}

void UMotoRiderComponent::GoGrounded(bool bInterruptMontages)
{
	ACharacter* C = Character.Get();
	if (!C)
	{
		return;
	}
	const EMotoRiderState From = State;
	// State first: montage-ended callbacks fired by the stop below must see Grounded and do nothing.
	EnterState(EMotoRiderState::Grounded);

	if (bInterruptMontages)
	{
		if (UAnimInstance* AI = GetAnimInstance())
		{
			FMontageBlendSettings Blend;
			Blend.Blend.BlendTime = InterruptBlendSeconds;
			Blend.BlendMode = EMontageBlendMode::Inertialization;
			AI->Montage_StopWithBlendSettings(Blend, nullptr);
		}
	}
	if (MotionWarping)
	{
		MotionWarping->RemoveWarpTarget(WarpTargetName);
	}
	if (From == EMotoRiderState::Mounted)
	{
		if (UMotoCrashMonitorComponent* M = Monitor.Get())
		{
			M->SetArmed(false);
		}
	}

	if (C->GetAttachParentActor())
	{
		C->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	}
	C->SetActorRotation(FRotator(0.f, C->GetActorRotation().Yaw, 0.f), ETeleportType::TeleportPhysics);
	C->bUseControllerRotationYaw = bSavedUseControllerYaw;
	SetCapsuleCollision(true);
	// Walking finds the floor this frame (the bike flank or the road); without a floor it falls.
	C->GetCharacterMovement()->SetMovementMode(MOVE_Walking);

	bTipMirror = false; // the AnimGraph Mirror node blends this change with inertialization
}

// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// high-speed pipeline: ragdoll + physical animation → recover
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
void UMotoRiderComponent::BeginRagdoll(const FVector& BikeVelocity)
{
	ACharacter* C = Character.Get();
	if (!C)
	{
		return;
	}
	USkeletalMeshComponent* Mesh = C->GetMesh();

	C->DetachFromActor(FDetachmentTransformRules::KeepWorldTransform);
	C->GetCharacterMovement()->DisableMovement();
	SetCapsuleCollision(false);
	bTipMirror = false;

	SavedMeshCollisionProfile = Mesh->GetCollisionProfileName();
	Mesh->SetCollisionProfileName(RagdollCollisionProfile);
	Mesh->SetAllBodiesBelowSimulatePhysics(PelvisBone, true, true);
	Mesh->SetAllPhysicsLinearVelocity(BikeVelocity, false);

	if (PhysAnim)
	{
		FPhysicalAnimationData Drive;
		Drive.bIsLocalSimulation = true;
		Drive.OrientationStrength = PhysAnimOrientationStrength;
		Drive.AngularVelocityStrength = PhysAnimAngularVelocityStrength;
		Drive.PositionStrength = 0.f;
		Drive.VelocityStrength = 0.f;
		Drive.MaxLinearForce = 0.f;
		Drive.MaxAngularForce = PhysAnimMaxAngularForce;
		// Pelvis itself stays free; limbs and spine brace toward the Moto_Ragdoll state pose, then go limp.
		PhysAnim->ApplyPhysicalAnimationSettingsBelow(PelvisBone, Drive, false);
		PhysAnim->SetStrengthMultiplyer(1.f);
	}
	PhysAnimAlpha = 1.f;
	SettleTimer = 0.f;
	EnterState(EMotoRiderState::Ragdoll);
}

void UMotoRiderComponent::TickRagdoll(float Dt)
{
	ACharacter* C = Character.Get();
	if (!C)
	{
		return;
	}
	USkeletalMeshComponent* Mesh = C->GetMesh();
	const FVector Pelvis = Mesh->GetSocketLocation(PelvisBone);

	// Keep the (non-colliding) capsule on the body so the camera, streaming and recovery follow it.
	FVector Loc = Pelvis;
	FVector Ground;
	if (TraceGround(Pelvis, Ground) && Pelvis.Z - Ground.Z < 120.f)
	{
		Loc.Z = Ground.Z + CapsuleHalfHeight();
	}
	C->SetActorLocation(Loc, false, nullptr, ETeleportType::None);

	PhysAnimAlpha = FMath::Max(0.f, PhysAnimAlpha - Dt / FMath::Max(PhysAnimFadeSeconds, 0.01f));
	if (PhysAnim)
	{
		PhysAnim->SetStrengthMultiplyer(PhysAnimAlpha);
	}

	const float PelvisSpeed = Mesh->GetPhysicsLinearVelocity(PelvisBone).Size();
	SettleTimer = PelvisSpeed < RagdollSettleSpeedCms ? SettleTimer + Dt : 0.f;
	if (StateTime >= RagdollMinSeconds && SettleTimer >= RagdollSettleSeconds)
	{
		RecoverFromRagdoll();
	}
}

void UMotoRiderComponent::RecoverFromRagdoll()
{
	ACharacter* C = Character.Get();
	if (!C)
	{
		return;
	}
	USkeletalMeshComponent* Mesh = C->GetMesh();
	UAnimInstance* AI = GetAnimInstance();

	const FVector Pelvis = Mesh->GetSocketLocation(PelvisBone);
	const FVector Chest = Mesh->GetSocketLocation(ChestBone);
	const FVector ThighL = Mesh->GetSocketLocation(ThighLeftBone);
	const FVector ThighR = Mesh->GetSocketLocation(ThighRightBone);
	const FVector BodyUp = (Chest - Pelvis).GetSafeNormal();
	const FVector BodyRight = (ThighR - ThighL).GetSafeNormal();
	const FVector Belly = FVector::CrossProduct(BodyRight, BodyUp); // forward of an upright body
	const bool bFaceUp = Belly.Z > 0.f;

	FVector HeadDir(BodyUp.X, BodyUp.Y, 0.f);
	HeadDir = HeadDir.GetSafeNormal(UE_SMALL_NUMBER, C->GetActorForwardVector());
	// Face down: stand up facing where the head points. Face up: sit up, so face the feet.
	const float Yaw = (bFaceUp ? -HeadDir : HeadDir).Rotation().Yaw;

	// Snapshot the physics pose BEFORE turning simulation off (AnimGraph blends from it).
	if (AI)
	{
		AI->SavePoseSnapshot(RagdollSnapshotName);
	}
	Mesh->SetAllBodiesSimulatePhysics(false);
	if (PhysAnim)
	{
		PhysAnim->SetStrengthMultiplyer(0.f);
	}
	if (SavedMeshCollisionProfile != NAME_None)
	{
		Mesh->SetCollisionProfileName(SavedMeshCollisionProfile);
	}

	FVector Loc = Pelvis;
	FVector Ground;
	Loc.Z = TraceGround(Pelvis, Ground) ? Ground.Z + CapsuleHalfHeight() : Pelvis.Z + CapsuleHalfHeight() * 0.5f;
	C->SetActorLocationAndRotation(Loc, FRotator(0.f, Yaw, 0.f), false, nullptr, ETeleportType::TeleportPhysics);

	SnapshotAlpha = 1.f;
	GoGrounded(false);

	// The get-up clips start with their root under the pelvis (face down: head toward +X of the root, face up: feet
	// toward +X), which is where the capsule was just put. Root motion walks the capsule to the feet. The ragdoll
	// snapshot (SnapshotAlpha) covers the difference between the physics pose and the clip's first frame.
	UAnimMontage* GetUp = bFaceUp ? GetUpFaceUpMontage : GetUpFaceDownMontage;
	if (AI && GetUp)
	{
		const float Length = AI->Montage_Play(GetUp, 1.f, EMontagePlayReturnType::MontageLength, 0.f, true);
		if (Length > 0.f)
		{
			ActiveGetUp = GetUp;
			GetUpTime = 0.f;
			GetUpLength = Length;
			AI->Montage_SetEndDelegate(GetUpEndedDelegate, GetUp);
		}
	}
}

// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
// per-frame
// ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
void UMotoRiderComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	SCOPE_CYCLE_COUNTER(STAT_MotoRiderTick);

	const float Dt = FMath::Max(DeltaTime, 1.e-4f);
	StateTime += Dt;

	switch (State)
	{
	case EMotoRiderState::Mounted:
		TickMounted(Dt);
		break;
	case EMotoRiderState::TipCrouch:
		TickTip(Dt);
		break;
	case EMotoRiderState::Ragdoll:
		TickRagdoll(Dt);
		break;
	default:
		break;
	}

	if (ActiveGetUp)
	{
		GetUpTime += Dt;
		if (GetUpTime > GetUpLength + 1.f)
		{
			ActiveGetUp = nullptr; // safety net if the end delegate was cleared by someone else's Montage_Play
		}
	}

	if (SnapshotAlpha > 0.f)
	{
		SnapshotAlpha = FMath::Max(0.f, SnapshotAlpha - Dt / FMath::Max(RecoverBlendSeconds, 0.01f));
	}

	TickPelvis(Dt);
	TickCamera(Dt);
}

void UMotoRiderComponent::TickMounted(float Dt)
{
	const UMotoCrashMonitorComponent* M = Monitor.Get();
	const float Roll = M ? M->GetSignedRollDeg() : 0.f;
	const float TargetLean = FMath::Clamp(Roll / MaxRideLeanDeg, -1.f, 1.f);
	LeanSmoothed = FMath::FInterpTo(LeanSmoothed, TargetLean, Dt, LeanSmoothingSpeed);

	// Rider-on-suspension: damped spring excited by the bike's vertical acceleration (pelvis sinks on compression).
	const float UpAccel = M ? M->GetUpAcceleration() : 0.f;
	const float Accel = -SuspensionStiffness * SuspensionPos - SuspensionDamping * SuspensionVel - UpAccel;
	SuspensionVel += Accel * Dt;
	SuspensionPos += SuspensionVel * Dt;
	if (FMath::Abs(SuspensionPos) > SuspensionMaxCm)
	{
		SuspensionPos = FMath::Clamp(SuspensionPos, -SuspensionMaxCm, SuspensionMaxCm);
		SuspensionVel = 0.f;
	}
}

void UMotoRiderComponent::TickPelvis(float Dt)
{
	FVector Desired = FVector::ZeroVector;
	const ACharacter* C = Character.Get();

	if (State == EMotoRiderState::Mounted)
	{
		const AActor* B = Bike.Get();
		const FVector BikeUp = B ? B->GetActorUpVector() : FVector::UpVector;
		Desired = BikeUp * SuspensionPos;
	}
	else if (State == EMotoRiderState::ReactionIdle && C)
	{
		const float Ramp = FMath::SmoothStep(WeightShiftStartSeconds, WeightShiftStartSeconds + 1.2f, StateTime);
		const float Phase = (StateTime - WeightShiftStartSeconds) * (2.f * UE_PI / FMath::Max(WeightShiftPeriodSeconds, 0.5f));
		const float Sway = FMath::Sin(Phase) * WeightShiftCm * Ramp;
		// Lateral shift with a small drop on either side (weight sits into the loaded hip).
		Desired = C->GetActorRightVector() * Sway - FVector(0.f, 0.f, FMath::Abs(Sway) * 0.3f);
	}

	PelvisOffsetWS = FMath::VInterpTo(PelvisOffsetWS, Desired, Dt, State == EMotoRiderState::Mounted ? 30.f : 6.f);
}

const FMotoCameraProfile& UMotoRiderComponent::ProfileForState() const
{
	switch (State)
	{
	case EMotoRiderState::Mounted:      return RideCamera;
	case EMotoRiderState::TipCrouch:    return TipCamera;
	case EMotoRiderState::StandOnBike:  return StandCamera;
	case EMotoRiderState::ReactionIdle: return ReactionCamera;
	case EMotoRiderState::Ragdoll:      return RagdollCamera;
	default:                            return GroundCamera;
	}
}

void UMotoRiderComponent::TickCamera(float Dt)
{
	if (!SpringArm || !Camera)
	{
		return;
	}
	const FMotoCameraProfile& P = ProfileForState();
	const float A = 1.f - FMath::Exp(-CameraBlendSpeed * Dt);

	float FovTarget = P.FieldOfView;
	if (State == EMotoRiderState::Mounted && Monitor.IsValid())
	{
		FovTarget += FMath::Min(RideFovMaxBonus, Monitor->GetSpeedMph() * RideFovPerMph);
	}

	SpringArm->TargetArmLength = FMath::Lerp(SpringArm->TargetArmLength, P.ArmLength, A);
	// Lag stays enabled; a lag speed of 0 means "no lag" inside USpringArmComponent's interpolation.
	SpringArm->bEnableCameraLag = true;
	SpringArm->bEnableCameraRotationLag = true;
	SpringArm->CameraLagSpeed = FMath::Lerp(SpringArm->CameraLagSpeed, P.LagSpeed, A);
	SpringArm->CameraRotationLagSpeed = FMath::Lerp(SpringArm->CameraRotationLagSpeed, P.RotationLagSpeed, A);
	Camera->SetFieldOfView(FMath::Lerp(Camera->FieldOfView, FovTarget, A));

	// Micro-shake: impact impulse (decaying) or slide rumble, sum of incommensurate sines = cheap smooth noise.
	ShakeAmplitude *= FMath::Exp(-ShakeDecay * Dt);
	float Rumble = 0.f;
	if (State == EMotoRiderState::TipCrouch && Monitor.IsValid())
	{
		Rumble = SlideRumbleDeg * FMath::Clamp(Monitor->GetSpeedCms() / 600.f, 0.f, 1.f);
	}
	const float Amp = FMath::Max(ShakeAmplitude, Rumble);
	if (Amp > 0.002f || bShakeApplied)
	{
		ShakeTime += Dt;
		const float W = 2.f * UE_PI * ShakeFrequencyHz * ShakeTime;
		const FRotator Offset(
			Amp * (0.6f * FMath::Sin(W) + 0.4f * FMath::Sin(1.73f * W + 1.1f)),
			Amp * 0.7f * (0.6f * FMath::Sin(1.31f * W + 0.4f) + 0.4f * FMath::Sin(2.11f * W + 2.3f)),
			Amp * 0.5f * FMath::Sin(0.87f * W + 0.7f));
		Camera->SetRelativeRotation(CameraBaseRelativeRotation + Offset);
		bShakeApplied = Amp > 0.002f;
	}
}
