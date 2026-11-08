using UnrealBuildTool;

public class ElectroWorld : ModuleRules
{
	public ElectroWorld(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "ApplicationCore", "InputCore", "EnhancedInput", "Json", "JsonUtilities", "UMG", "Slate", "SlateCore", "ImageCore", "RenderCore", "RHI", "ProceduralMeshComponent", "ChaosClothAssetEngine" });
	}
}
