// UMotoRiderAnimInstance — parent class of ABP_PlayerCharacter (Class Settings ▸ Parent Class).
//
// Game thread (NativeUpdateAnimation): copies the rider state into plain members the AnimGraph reads through
// Property Access / fast path, and produces every Control Rig input of CR_MotoSurfaceIK in COMPONENT space:
//   * hands  → bike grip sockets               (riding)
//   * feet   → peg sockets (riding) or line traces onto the tilted bike flank / road (tip, rise, reaction, standing on
//              the bike afterwards). Traces start from last frame's foot XY, so they never feed back vertically.
//   * pelvis → seat-socket correction delta + suspension / weight-shift offset.
// The IK alphas themselves are NOT computed here: the rig reads the HandIK_Alpha / FootIK_Alpha / PelvisLock_Alpha
// curves authored in the clips (Blender script) and takes max(FootIK_Alpha, FootIKOverride).
// No heap allocations per frame: fixed members, one prebuilt FCollisionQueryParams.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "CollisionQueryParams.h"
#include "MotoKitTypes.h"
#include "MotoRiderAnimInstance.generated.h"

class UMotoRiderComponent;
class UMeshComponent;

UCLASS(Transient, Blueprintable)
class MOTOKIT_API UMotoRiderAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	// ───────────── state (transition rules read these bools directly = fast path) ─────────────
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	EMotoRiderState MotoState = EMotoRiderState::Grounded;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	bool bMounted = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	bool bTipping = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	bool bStandingUpOnBike = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	bool bReacting = false;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	bool bGrounded = true;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	bool bRagdoll = false;

	/** Bound to the Mirror node (Anim_Moto clips are authored falling to the rider's LEFT). */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|State")
	bool bTipMirror = false;

	/** -1..1 hang-off lean. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|Riding")
	float Lean = 0.f;

	/** Explicit Time for the Sequence Evaluator on Anim_Moto_Ride_Lean_Blend: 1.75 s = full left, 3.0 s = full right. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|Riding")
	float RideLeanTime = 2.375f;

	/** Blend alpha of the ragdoll pose snapshot (1 → 0 after recovery). */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|Ragdoll")
	float RagdollSnapshotAlpha = 0.f;

	/** Alpha of the Control Rig node: 0 skips CR_MotoSurfaceIK completely during normal locomotion. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	float SurfaceIKNodeAlpha = 0.f;

	// ───────────── Control Rig inputs (component space, cm) ─────────────
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector HandTargetL = FVector::ZeroVector;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector HandTargetR = FVector::ZeroVector;

	/** Ankle (foot bone) target. Z is always used; XY only as much as FootLockXY. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector FootTargetL = FVector::ZeroVector;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector FootTargetR = FVector::ZeroVector;

	/** Surface normal under each foot; the rig tilts the animated foot by (Up → Normal). */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector FootNormalL = FVector::UpVector;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector FootNormalR = FVector::UpVector;

	/** 1 = feet pinned to the peg XY too (riding); 0 = keep animated XY, only height/tilt from the surface. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	float FootLockXY = 0.f;

	/** Foot IK forced on without a curve (standing on the bike in normal locomotion). */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	float FootIKOverride = 0.f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector PelvisOffset = FVector::ZeroVector;

	/** Seat socket minus where the clip expects the seated pelvis (component space). Applied × PelvisLock_Alpha. */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	FVector PelvisLockDelta = FVector::ZeroVector;

	/** Ankle height above the sole, measured from the reference pose (foot_l component Z). */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Moto|IK")
	float AnkleHeight = 8.f;

	// ───────────── tuning ─────────────
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	FName FootLeftBone = TEXT("foot_l");

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	FName FootRightBone = TEXT("foot_r");

	/** > 0 overrides the measured ankle height. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	float AnkleHeightOverride = 0.f;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	float FootTraceAbove = 50.f;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	float FootTraceBelow = 75.f;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	float FootTargetInterpSpeed = 22.f;

	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	TEnumAsByte<ECollisionChannel> FootTraceChannel = ECC_Visibility;

	/** How fast the "standing on the bike" foot IK fades in/out in Grounded_Locomotion. */
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category = "Moto|IK")
	float FootIKOverrideFadeSpeed = 8.f;

protected:
	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;

private:
	void TraceFoot(FName Bone, UMeshComponent* Bike, const FTransform& ComponentXf, float Dt, FVector& InOutTarget, FVector& InOutNormal) const;
	FVector SocketCS(UMeshComponent* Bike, FName Socket, const FTransform& ComponentXf, const FVector& Fallback) const;
	FVector SeatDeltaCS(const UMotoRiderComponent& R, UMeshComponent* Bike, const FTransform& ComponentXf) const;

	TWeakObjectPtr<UMotoRiderComponent> Rider;
	FCollisionQueryParams FootParams;
	bool bFootTargetsValid = false;
};
