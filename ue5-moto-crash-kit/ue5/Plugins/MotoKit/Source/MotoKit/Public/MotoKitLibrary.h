// UMotoKitLibrary — mobile animation performance setup (iOS / A18 target, locked 60 fps).
#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "MotoKitLibrary.generated.h"

class USkeletalMeshComponent;

UCLASS()
class MOTOKIT_API UMotoKitLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * Call once (BeginPlay) for every rider / bike skeletal mesh.
	 *  bIsLocalPlayer = true : full-rate update and evaluation always (the player is always close and on screen);
	 *                          URO off, pose ticks even when the camera briefly loses it (crash cams).
	 *  bIsLocalPlayer = false: Update Rate Optimizations on with a distance/LOD frame-skip map
	 *                          (LOD0 every frame, LOD1 every 2nd, LOD2 every 3rd, LOD3+ every 4th), interpolation of
	 *                          skipped frames, and no pose ticking when not rendered.
	 * Allocates only here (the LOD map), never per frame.
	 */
	UFUNCTION(BlueprintCallable, Category = "Moto|Performance")
	static void ApplyMobileAnimSettings(USkeletalMeshComponent* Mesh, bool bIsLocalPlayer);

	UFUNCTION(BlueprintPure, Category = "Moto|Units")
	static float CmPerSecToMph(float CmPerSec);

	UFUNCTION(BlueprintPure, Category = "Moto|Units")
	static float MphToCmPerSec(float Mph);
};
