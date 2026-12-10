// MotoKit runtime module.
using UnrealBuildTool;

public class MotoKit : ModuleRules
{
	public MotoKit(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"MotionWarping"
		});
	}
}
