using UnrealBuildTool;
public class WorldifactCoastEditorTarget : TargetRules {
    public WorldifactCoastEditorTarget(TargetInfo Target) : base(Target) {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
        ExtraModuleNames.Add("WorldifactCoast");
    }
}
