// MotoKit shared types: rider states, crash classes, camera profiles, unit conversions.
#pragma once

#include "CoreMinimal.h"
#include "Stats/Stats.h"
#include "MotoKitTypes.generated.h"

MOTOKIT_API DECLARE_LOG_CATEGORY_EXTERN(LogMotoKit, Log, All);

DECLARE_STATS_GROUP(TEXT("MotoKit"), STATGROUP_MotoKit, STATCAT_Advanced);

/** Rider life-cycle. The AnimBP state machine mirrors this 1:1 (see docs/AnimBP_StateMachine.md). */
UENUM(BlueprintType)
enum class EMotoRiderState : uint8
{
	Grounded      UMETA(DisplayName = "Grounded_Locomotion"),
	Mounted       UMETA(DisplayName = "Moto_Mounted"),
	TipCrouch     UMETA(DisplayName = "Moto_TipCrouch_Recovery"),
	StandOnBike   UMETA(DisplayName = "Moto_StandOnBike"),
	ReactionIdle  UMETA(DisplayName = "Moto_Reaction_Idle"),
	Ragdoll       UMETA(DisplayName = "Moto_Ragdoll")
};

/** Which pipeline a crash goes down. LowSpeedTip never ragdolls. */
UENUM(BlueprintType)
enum class EMotoCrashType : uint8
{
	LowSpeedTip,
	HighSpeedCrash
};

/** Spring-arm / camera targets for one rider state. Values are blended exponentially, never snapped. */
USTRUCT(BlueprintType)
struct MOTOKIT_API FMotoCameraProfile
{
	GENERATED_BODY()

	/** Spring arm TargetArmLength (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float ArmLength = 300.f;

	/** Spring arm CameraLagSpeed. Lower = heavier, floatier camera. 0 = no lag. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float LagSpeed = 10.f;

	/** Spring arm CameraRotationLagSpeed. 0 = no rotation lag. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float RotationLagSpeed = 10.f;

	/** Camera horizontal field of view (degrees). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Moto|Camera")
	float FieldOfView = 90.f;

	FMotoCameraProfile() = default;
	FMotoCameraProfile(float InArmLength, float InLagSpeed, float InRotationLagSpeed, float InFieldOfView)
		: ArmLength(InArmLength), LagSpeed(InLagSpeed), RotationLagSpeed(InRotationLagSpeed), FieldOfView(InFieldOfView)
	{
	}
};

namespace MotoUnits
{
	/** Unreal velocity (cm/s) to miles per hour. */
	constexpr float CmPerSecToMph = 0.0223694f;
	/** Miles per hour to cm/s. */
	constexpr float MphToCmPerSec = 44.704f;
}
