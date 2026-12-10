// UMotoCrashMonitorComponent — add to the motorcycle actor.
// Watches the bike body every frame (post-physics) and classifies a crash:
//   * roll/tilt from vertical > CrashRollDeg (55°) held for RollHoldSeconds, or
//   * a blocking hit against an obstacle (normal mostly horizontal) with approach speed >= ImpactApproachMph.
// Speed used for the decision is the PRE-impact speed (previous physics frame), so a wall that zeroes the
// velocity in one frame still reports the speed the rider actually hit it at.
//   speed <  LowSpeedThresholdMph (22 mph)  -> EMotoCrashType::LowSpeedTip    (anim pipeline, NO ragdoll)
//   speed >= LowSpeedThresholdMph            -> EMotoCrashType::HighSpeedCrash (physical animation + ragdoll)
// No heap allocation after BeginPlay.
#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "MotoKitTypes.h"
#include "MotoCrashMonitorComponent.generated.h"

class UPrimitiveComponent;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_FourParams(FMotoCrashSignature, EMotoCrashType, CrashType, float, SpeedMph, FVector, BikeVelocity, bool, bFellToLeft);

UCLASS(ClassGroup = (Moto), meta = (BlueprintSpawnableComponent))
class MOTOKIT_API UMotoCrashMonitorComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UMotoCrashMonitorComponent();

	/** Below this speed a crash is a low-speed tip (animation pipeline). At or above: ragdoll. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Crash", meta = (ClampMin = "0"))
	float LowSpeedThresholdMph = 22.f;

	/** Tilt from vertical (roll, or pitch on a flip) that counts as going down. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Crash", meta = (ClampMin = "10", ClampMax = "89"))
	float CrashRollDeg = 55.f;

	/** The tilt must stay past CrashRollDeg this long (filters a single-frame physics spike). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Crash", meta = (ClampMin = "0"))
	float RollHoldSeconds = 0.12f;

	/** Minimum speed INTO an obstacle (velocity along the hit normal) that counts as a crash. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Crash", meta = (ClampMin = "0"))
	float ImpactApproachMph = 9.f;

	/** Hits whose normal Z is above this are ground / ramps and never count as an obstacle impact. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Crash", meta = (ClampMin = "0", ClampMax = "1"))
	float ObstacleNormalMaxZ = 0.55f;

	/** Ignore everything for this long after arming (mounting can jolt the bike). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Crash", meta = (ClampMin = "0"))
	float ArmDelaySeconds = 0.35f;

	/** Fired once per crash; the monitor disarms itself when it fires. */
	UPROPERTY(BlueprintAssignable, Category = "Moto|Crash")
	FMotoCrashSignature OnCrash;

	/** Arm (rider on board) or disarm. InRider's own hits are ignored. */
	UFUNCTION(BlueprintCallable, Category = "Moto|Crash")
	void SetArmed(bool bInArmed, AActor* InRider = nullptr);

	UFUNCTION(BlueprintPure, Category = "Moto|Crash")
	bool IsArmed() const { return bArmed; }

	/** Current speed in mph. */
	UFUNCTION(BlueprintPure, Category = "Moto|Crash")
	float GetSpeedMph() const { return Speed * MotoUnits::CmPerSecToMph; }

	/** Current speed in cm/s. */
	UFUNCTION(BlueprintPure, Category = "Moto|Crash")
	float GetSpeedCms() const { return Speed; }

	/** Signed roll in degrees: + = bike leaning / lying to ITS left, - = to its right. */
	UFUNCTION(BlueprintPure, Category = "Moto|Crash")
	float GetSignedRollDeg() const { return SignedRollDeg; }

	/** Angle between the bike's up axis and world up, degrees (0 = upright). */
	UFUNCTION(BlueprintPure, Category = "Moto|Crash")
	float GetTiltFromVerticalDeg() const { return TiltDeg; }

	/** Low-passed acceleration along the bike's up axis (cm/s^2). Drives the rider's suspension bounce. */
	UFUNCTION(BlueprintPure, Category = "Moto|Crash")
	float GetUpAcceleration() const { return SmoothedUpAccel; }

	UFUNCTION(BlueprintPure, Category = "Moto|Crash")
	FVector GetBikeVelocity() const { return Velocity; }

	/** Test hook: fire a crash now as if it happened at SpeedMph (e.g. ForceCrash(12, true) to test the tip). */
	UFUNCTION(BlueprintCallable, Category = "Moto|Crash")
	void ForceCrash(float SpeedMph, bool bFellToLeft);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	UFUNCTION()
	void HandleBodyHit(UPrimitiveComponent* HitComponent, AActor* OtherActor, UPrimitiveComponent* OtherComp, FVector NormalImpulse, const FHitResult& Hit);

private:
	void Fire(float SpeedCms, const FVector& BikeVelocity, bool bFellToLeft);

	TWeakObjectPtr<UPrimitiveComponent> Body;
	TWeakObjectPtr<AActor> Rider;

	FVector Velocity = FVector::ZeroVector;
	FVector PrevVelocity = FVector::ZeroVector;
	FVector RightAxis = FVector::RightVector;
	float Speed = 0.f;
	float SignedRollDeg = 0.f;
	float TiltDeg = 0.f;
	float SmoothedUpAccel = 0.f;
	float RollTimer = 0.f;
	float SpeedAtRollStart = 0.f;
	FVector VelocityAtRollStart = FVector::ZeroVector;
	float ArmedTime = 0.f;
	bool bArmed = false;
	bool bHasPrevVelocity = false;
};
