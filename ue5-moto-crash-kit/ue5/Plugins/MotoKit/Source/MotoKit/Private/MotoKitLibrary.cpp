#include "MotoKitLibrary.h"
#include "MotoKitTypes.h"
#include "Components/SkeletalMeshComponent.h"

void UMotoKitLibrary::ApplyMobileAnimSettings(USkeletalMeshComponent* Mesh, bool bIsLocalPlayer)
{
	if (!Mesh)
	{
		return;
	}

	if (bIsLocalPlayer)
	{
		Mesh->bEnableUpdateRateOptimizations = false;
		Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPose;
		return;
	}

	Mesh->bEnableUpdateRateOptimizations = true;
	Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;

	// AnimUpdateRateParams is created by FAnimUpdateRateManager when the component registers with URO enabled.
	if (FAnimUpdateRateParameters* Params = Mesh->AnimUpdateRateParams)
	{
		Params->bShouldUseLodMap = true;
		Params->LODToFrameSkipMap.Empty(4);
		Params->LODToFrameSkipMap.Add(0, 0); // LOD0: every frame
		Params->LODToFrameSkipMap.Add(1, 1); // LOD1: every 2nd frame
		Params->LODToFrameSkipMap.Add(2, 2); // LOD2: every 3rd frame
		Params->LODToFrameSkipMap.Add(3, 3); // LOD3+: every 4th frame
		Params->BaseNonRenderedUpdateRate = 4;
		Params->MaxEvalRateForInterpolation = 4;
	}
	else
	{
		UE_LOG(LogMotoKit, Warning, TEXT("ApplyMobileAnimSettings(%s): AnimUpdateRateParams not created yet; call after the mesh is registered (BeginPlay)."), *Mesh->GetName());
	}
}

float UMotoKitLibrary::CmPerSecToMph(float CmPerSec)
{
	return CmPerSec * MotoUnits::CmPerSecToMph;
}

float UMotoKitLibrary::MphToCmPerSec(float Mph)
{
	return Mph * MotoUnits::MphToCmPerSec;
}
