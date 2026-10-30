using UnrealBuildTool;

public class ElectroWorldEditorTarget : TargetRules
{
	public ElectroWorldEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("ElectroWorld");
	}
}
