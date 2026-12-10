// UMotoRiderComponent — add to the player Character (the one that has the Mesh, CharacterMovement, a SpringArm +
// Camera and a MotionWarping component).
//
// Owns the whole rider life-cycle:
//   Mount ─► Mounted ──(LowSpeedTip  <22 mph)──► TipCrouch ─► StandOnBike (root-motion rise, motion-warped onto the
//                                                             bike flank) ─► ReactionIdle (head-grab montage, upper
//                                                             body) ─► Grounded
//                    └─(HighSpeedCrash ≥22 mph)─► Ragdoll (physical animation fading out) ─► recover ─► Grounded
//                                                    (+ face-down / face-up get-up montage, root motion, FullBody)
// Any of TipCrouch (after InterruptibleAfterTipSeconds) / StandOnBike / ReactionIdle is cancelled on the SAME frame
// the player pushes the stick or presses jump (NotifyMoveInput / NotifyJumpPressed): montages stop with an
// inertialization blend and CharacterMovement is back in Walking before the movement component ticks.
//
// It also drives the crash camera (spring-arm length / lag, FOV tightening, procedural micro-shake), the rider's
// suspension bounce and the post-reaction weight shift (fed to CR_MotoSurfaceIK through UMotoRiderAnimInstance).
//
// Per-tick work is allocation-free: fixed members only, traces use a prebuilt FCollisionQueryParams.
#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "CollisionQueryParams.h"
#include "Animation/AnimInstance.h"
#include "MotoKitTypes.h"
#include "MotoRiderComponent.generated.h"

class ACharacter;
class UAnimMontage;
class UMeshComponent;
class USpringArmComponent;
class UCameraComponent;
class UPhysicalAnimationComponent;
class UMotionWarpingComponent;
class UMotoCrashMonitorComponent;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FMotoRiderStateChanged, EMotoRiderState, OldState, EMotoRiderState, NewState);

UCLASS(ClassGroup = (Moto), meta = (BlueprintSpawnableComponent))
class MOTOKIT_API UMotoRiderComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UMotoRiderComponent();

	/** Pose snapshot name used by the ragdoll recovery (AnimGraph: Pose Snapshot node, Snapshot Name = this). */
	static const FName RagdollSnapshotName;

	// ───────────────────────────── Animation assets ─────────────────────────────
	/** AM_Moto_StandOnBike_Rise: slot DefaultGroup.FullBody, root motion on, Motion Warping window "BikeTop". */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation")
	TObjectPtr<UAnimMontage> RiseMontage;

	/** AM_Moto_Reaction_HeadGrab: slot UpperBodyGroup.UpperBody, additive (local space, base = its own frame 0). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation")
	TObjectPtr<UAnimMontage> ReactionMontage;

	/** AM_Moto_GetUp_FaceDown (slot FullBody, root motion). Starts prone with the head along the capsule's forward.
	 *  Without a get-up montage the ragdoll snapshot simply blends into locomotion. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation")
	TObjectPtr<UAnimMontage> GetUpFaceDownMontage;

	/** AM_Moto_GetUp_FaceUp (slot FullBody, root motion). Starts supine with the feet along the capsule's forward. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation")
	TObjectPtr<UAnimMontage> GetUpFaceUpMontage;

	/** Fraction of the get-up montage that cannot be cancelled. 0.75 = the rider is on their feet
	 *  (face down: frame ~99 of 131, face up: frame ~105 of 139). Stick / jump after it cancel with an inertial blend. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation", meta = (ClampMin = "0.0", ClampMax = "1.0"))
	float GetUpInterruptibleFraction = 0.75f;

	/** Warp target name used by the rise montage's Motion Warping notify (Skew Warp). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation")
	FName WarpTargetName = TEXT("BikeTop");

	/** Length of Anim_Moto_LowSpeedTip_To_Crouch (102 frames @ 60 fps). The rise never starts before this. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation")
	float TipClipSeconds = 1.70f;

	/** Inertialization time used when the player cancels a montage (stick / jump / remount). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation", meta = (ClampMin = "0.05", ClampMax = "0.5"))
	float InterruptBlendSeconds = 0.20f;

	/** The tip itself cannot be cancelled during its first part (hands are still coming off the bars). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Animation")
	float InterruptibleAfterTipSeconds = 0.60f;

	/** Stick magnitude that counts as "the player wants to move". */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Input", meta = (ClampMin = "0", ClampMax = "1"))
	float MoveInputDeadzone = 0.25f;

	/** Bike roll that maps to full hang-off lean in Anim_Moto_Ride_Lean_Blend. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Riding", meta = (ClampMin = "5"))
	float MaxRideLeanDeg = 45.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Riding")
	float LeanSmoothingSpeed = 10.f;

	// ───────────────────────────── Bike sockets (on the bike's mesh) ─────────────────────────────
	/** Where the rider's ROOT bone sits while riding (ground level under the seat). Its presence identifies the bike mesh. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FName RiderRootSocket = TEXT("RiderRoot");

	/** Pelvis lock target (place it on the pelvis bone of the ride pose). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FName SeatSocket = TEXT("Seat");

	/** Where the ride clip itself puts the pelvis, in the RiderRoot frame (X fwd, Y right, Z up, cm): Blender
	 *  moto_report.json ▸ bike_sockets_cm_from_RiderRoot ▸ Seat. The pelvis lock applies (Seat − this) so the
	 *  authored hang-off hip slide is kept and only the bike's real seat height/position difference is corrected. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FVector SeatPelvisReferenceCm = FVector(-3.7f, 0.f, 84.3f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FName GripLeftSocket = TEXT("Grip_L");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FName GripRightSocket = TEXT("Grip_R");

	/** Foot peg sockets mark the ANKLE (foot_l / foot_r bone) position of the ride pose. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FName PegLeftSocket = TEXT("Peg_L");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FName PegRightSocket = TEXT("Peg_R");

	/** Optional: midpoint of the tyre contact line. The tipped rider is placed relative to it (else the bike root). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Sockets")
	FName TipAnchorSocket = TEXT("TipAnchor");

	// ───────────────────────────── Tip / rise ─────────────────────────────
	/** Rider root distance to the HIGH side of the tipped bike (to the bike's right after a left fall). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float TipSideOffsetCm = 25.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float TipForwardOffsetCm = 0.f;

	/** How hard the crouching rider follows the sliding bike (exponential approach, 1/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float TipFollowSpeed = 9.f;

	/** The stand-up starts once the tip clip has played and the bike is slower than this. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float BikeRestSpeedCms = 45.f;

	/** ...or after this long, even if the bike is still creeping. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float TipMaxWaitSeconds = 4.f;

	/** Rise root motion as authored (Blender ROOT_END): 25 cm toward the bike, 6 cm forward, 42 cm up. Used to
	 *  place the probe that finds the bike flank, and as the fallback warp target when the probe misses. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float RiseLateralCm = 25.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float RiseForwardCm = 6.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	float RiseNominalHeightCm = 42.f;

	/** Channel for ground traces (rider placement, ragdoll follow). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	TEnumAsByte<ECollisionChannel> GroundTraceChannel = ECC_Visibility;

	/** Where the rider is put on a normal Dismount, in the bike's yaw frame (X fwd, Y right, Z up), from RiderRoot. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Tip")
	FVector DismountOffset = FVector(0.f, -75.f, 10.f);

	// ───────────────────────────── Pelvis (fed to CR_MotoSurfaceIK as PelvisOffset) ─────────────────────────────
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Pelvis")
	float SuspensionStiffness = 180.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Pelvis")
	float SuspensionDamping = 14.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Pelvis")
	float SuspensionMaxCm = 4.f;

	/** Lateral weight shift amplitude after the head grab (ReactionIdle). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Pelvis")
	float WeightShiftCm = 2.5f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Pelvis")
	float WeightShiftPeriodSeconds = 4.2f;

	/** Reaction time at which the weight shift starts (the montage's sigh ends at ~5 s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Pelvis")
	float WeightShiftStartSeconds = 4.6f;

	// ───────────────────────────── Ragdoll ─────────────────────────────
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	FName PelvisBone = TEXT("pelvis");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	FName ChestBone = TEXT("spine_03");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	FName ThighLeftBone = TEXT("thigh_l");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	FName ThighRightBone = TEXT("thigh_r");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	FName RagdollCollisionProfile = TEXT("Ragdoll");

	/** Physical animation (local-space drives toward the bracing pose), faded to 0 over PhysAnimFadeSeconds. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float PhysAnimOrientationStrength = 1000.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float PhysAnimAngularVelocityStrength = 100.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float PhysAnimMaxAngularForce = 0.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float PhysAnimFadeSeconds = 0.8f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float RagdollMinSeconds = 1.5f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float RagdollSettleSpeedCms = 30.f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float RagdollSettleSeconds = 0.6f;

	/** Pose-snapshot → animation blend after recovery. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Ragdoll")
	float RecoverBlendSeconds = 0.35f;

	// ───────────────────────────── Camera ─────────────────────────────
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	FMotoCameraProfile RideCamera = FMotoCameraProfile(380.f, 14.f, 10.f, 88.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	FMotoCameraProfile TipCamera = FMotoCameraProfile(300.f, 5.f, 4.f, 76.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	FMotoCameraProfile StandCamera = FMotoCameraProfile(310.f, 7.f, 6.f, 80.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	FMotoCameraProfile ReactionCamera = FMotoCameraProfile(270.f, 8.f, 6.f, 72.f);

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	FMotoCameraProfile RagdollCamera = FMotoCameraProfile(430.f, 3.5f, 3.f, 82.f);

	/** Exponential blend rate between camera profiles (1/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float CameraBlendSpeed = 4.f;

	/** Speed widening of the FOV while riding. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float RideFovPerMph = 0.12f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float RideFovMaxBonus = 12.f;

	/** Impact micro-shake: degrees per mph of crash speed, capped, decaying exponentially. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float ImpactShakeDegPerMph = 0.06f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float ImpactShakeMaxDeg = 2.5f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float ShakeDecay = 3.f;

	/** Continuous rumble while the tipped bike is still sliding. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float SlideRumbleDeg = 0.35f;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float ShakeFrequencyHz = 13.f;

	// ───────────────────────────── API ─────────────────────────────
	/** Attach to Bike (must have a mesh with RiderRootSocket and a UMotoCrashMonitorComponent). */
	UFUNCTION(BlueprintCallable, Category = "Moto")
	bool Mount(AActor* Bike);

	/** Normal, voluntary dismount (no crash). */
	UFUNCTION(BlueprintCallable, Category = "Moto")
	void Dismount();

	/** Call from the IA_Move handler BEFORE AddMovementInput. Cancels a crash recovery the same frame. */
	UFUNCTION(BlueprintCallable, Category = "Moto|Input")
	void NotifyMoveInput(FVector2D MoveAxis);

	/** Call from the IA_Jump handler. Returns true if the character may Jump() this frame. */
	UFUNCTION(BlueprintCallable, Category = "Moto|Input")
	bool NotifyJumpPressed();

	/** True while locomotion input must be ignored (riding, ragdoll, first part of the tip, first part of a get-up). */
	UFUNCTION(BlueprintPure, Category = "Moto|Input")
	bool BlocksLocomotionInput() const;

	/** Bound to UMotoCrashMonitorComponent::OnCrash on Mount. Callable directly for tests. */
	UFUNCTION(BlueprintCallable, Category = "Moto")
	void ApplyCrash(EMotoCrashType CrashType, float SpeedMph, FVector BikeVelocity, bool bFellToLeft);

	UFUNCTION(BlueprintPure, Category = "Moto")
	EMotoRiderState GetRiderState() const { return State; }

	UFUNCTION(BlueprintPure, Category = "Moto")
	float GetStateTime() const { return StateTime; }

	/** True while a get-up montage is playing (RiderState is Grounded during it). */
	UFUNCTION(BlueprintPure, Category = "Moto")
	bool IsGettingUp() const { return ActiveGetUp != nullptr; }

	/** -1..1, + = hanging off into a LEFT turn. */
	UFUNCTION(BlueprintPure, Category = "Moto")
	float GetLean() const { return LeanSmoothed; }

	/** True when the tip went to the rider's RIGHT (clips are authored falling LEFT; the AnimGraph mirrors them). */
	UFUNCTION(BlueprintPure, Category = "Moto")
	bool IsTipMirrored() const { return bTipMirror; }

	UFUNCTION(BlueprintPure, Category = "Moto")
	float GetRagdollSnapshotAlpha() const { return SnapshotAlpha; }

	/** World-space pelvis offset (suspension bounce while riding, weight shift in the reaction). */
	UFUNCTION(BlueprintPure, Category = "Moto")
	FVector GetPelvisOffsetWorld() const { return PelvisOffsetWS; }

	UFUNCTION(BlueprintPure, Category = "Moto")
	UMeshComponent* GetBikeMesh() const { return BikeMesh.Get(); }

	UFUNCTION(BlueprintPure, Category = "Moto")
	AActor* GetBike() const { return Bike.Get(); }

	UPROPERTY(BlueprintAssignable, Category = "Moto")
	FMotoRiderStateChanged OnRiderStateChanged;

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;

private:
	void EnterState(EMotoRiderState NewState);
	void TickMounted(float Dt);
	void TickTip(float Dt);
	void TickRagdoll(float Dt);
	void TickPelvis(float Dt);
	void TickCamera(float Dt);

	void BeginTip(bool bFellToLeft);
	void BeginRise();
	void BeginReaction();
	void BeginRagdoll(const FVector& BikeVelocity);
	void RecoverFromRagdoll();
	void GoGrounded(bool bInterruptMontages);

	bool CanInterrupt() const;
	bool TraceGround(const FVector& Around, FVector& OutGround) const;
	void SetCapsuleCollision(bool bEnable);
	float CapsuleHalfHeight() const;
	FVector BikeFlatForward() const;
	UAnimInstance* GetAnimInstance() const;
	const FMotoCameraProfile& ProfileForState() const;

	void OnRiseMontageEnded(UAnimMontage* Montage, bool bInterrupted);
	void OnReactionMontageEnded(UAnimMontage* Montage, bool bInterrupted);
	void OnGetUpMontageEnded(UAnimMontage* Montage, bool bInterrupted);
	bool GetUpBlocksInput() const;
	void CancelGetUp();

	TWeakObjectPtr<ACharacter> Character;
	TWeakObjectPtr<AActor> Bike;
	TWeakObjectPtr<UMeshComponent> BikeMesh;
	TWeakObjectPtr<UMotoCrashMonitorComponent> Monitor;

	UPROPERTY(Transient)
	TObjectPtr<USpringArmComponent> SpringArm;

	UPROPERTY(Transient)
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(Transient)
	TObjectPtr<UPhysicalAnimationComponent> PhysAnim;

	UPROPERTY(Transient)
	TObjectPtr<UMotionWarpingComponent> MotionWarping;

	FCollisionQueryParams GroundParams;
	FCollisionQueryParams BikeParams;
	FOnMontageEnded RiseEndedDelegate;
	FOnMontageEnded ReactionEndedDelegate;
	FOnMontageEnded GetUpEndedDelegate;

	/** The get-up montage currently playing (null when none). Not a UPROPERTY: the montage asset is referenced by
	 *  GetUpFaceDownMontage / GetUpFaceUpMontage, which keep it alive. */
	UAnimMontage* ActiveGetUp = nullptr;
	float GetUpTime = 0.f;
	float GetUpLength = 0.f;

	EMotoRiderState State = EMotoRiderState::Grounded;
	float StateTime = 0.f;

	FMotoCameraProfile GroundCamera;
	FRotator CameraBaseRelativeRotation = FRotator::ZeroRotator;
	float ShakeAmplitude = 0.f;
	float ShakeTime = 0.f;
	bool bShakeApplied = false;

	float LeanSmoothed = 0.f;
	float SuspensionPos = 0.f;
	float SuspensionVel = 0.f;
	FVector PelvisOffsetWS = FVector::ZeroVector;

	float SnapshotAlpha = 0.f;
	float PhysAnimAlpha = 0.f;
	float SettleTimer = 0.f;

	bool bTipMirror = false;
	bool bSavedUseControllerYaw = true;
	TEnumAsByte<ECollisionEnabled::Type> SavedCapsuleCollision = ECollisionEnabled::QueryAndPhysics;
	FName SavedMeshCollisionProfile = NAME_None;
};
