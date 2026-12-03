using UnrealBuildTool;
public class WorldifactCoastTarget : TargetRules {
    public WorldifactCoastTarget(TargetInfo Target) : base(Target) {
        Type = TargetType.Game;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
        ExtraModuleNames.Add("WorldifactCoast");
    }
}
