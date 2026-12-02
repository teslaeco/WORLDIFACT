using UnrealBuildTool;

public class WorldifactCoast : ModuleRules {
    public WorldifactCoast(ReadOnlyTargetRules Target) : base(Target) {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new string[] {
            "Core", "CoreUObject", "Engine", "InputCore", "ProceduralMeshComponent", "Json"
        });
    }
}
