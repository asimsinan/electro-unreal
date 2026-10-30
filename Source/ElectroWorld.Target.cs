using UnrealBuildTool;

public class ElectroWorldTarget : TargetRules
{
	public ElectroWorldTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("ElectroWorld");
	}
}
