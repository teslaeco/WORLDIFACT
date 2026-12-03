using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using System.Linq;

// Materialize the georeferenced tile as a scene in the open Unity project.
public static class BuildAletsch
{
    const string Folder = "Assets/WorldifactAletsch";
    [MenuItem("WORLDIFACT/Open Aletsch 2025")]
    public static void OpenField()
    {
        if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
        var mesh = AssetDatabase.LoadAssetAtPath<GameObject>(Folder + "/Aletsch.fbx");
        var photo = AssetDatabase.LoadAssetAtPath<Texture2D>(Folder + "/Sentinel2B.jpg");
        if (!mesh || !photo) throw new System.IO.FileNotFoundException("Missing Aletsch FBX or Sentinel image");
        var path = Folder + "/Aletsch.unity";
        if (AssetDatabase.LoadAssetAtPath<SceneAsset>(path)) { EditorSceneManager.OpenScene(path); return; }
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var surface = (GameObject)PrefabUtility.InstantiatePrefab(mesh);
        var renderers = surface.GetComponentsInChildren<Renderer>();
        if (renderers.Length == 0) throw new System.InvalidOperationException("Mesh has no renderers");
        var shader = Shader.Find("Universal Render Pipeline/Lit");
        if (!shader) shader = Shader.Find("Standard");
        var material = new Material(shader) {name = "Sentinel 2B true colour"};
        if (material.HasProperty("_BaseMap")) material.SetTexture("_BaseMap", photo);
        if (material.HasProperty("_MainTex")) material.SetTexture("_MainTex", photo);
        AssetDatabase.CreateAsset(material, AssetDatabase.GenerateUniqueAssetPath(Folder + "/Sentinel2B.mat"));
        foreach (var renderer in renderers) renderer.sharedMaterials = Enumerable.Repeat(material, renderer.sharedMaterials.Length).ToArray();
        var bounds = renderers[0].bounds;
        foreach (var renderer in renderers) bounds.Encapsulate(renderer.bounds);
        var size = Mathf.Max(bounds.size.x, bounds.size.z);
        var light = new GameObject("Sun").AddComponent<Light>();
        light.type = LightType.Directional;
        light.transform.rotation = Quaternion.Euler(45, -40, 0);
        var camera = new GameObject("Field camera").AddComponent<Camera>();
        camera.tag = "MainCamera";
        camera.transform.position = bounds.center + size * new Vector3(.65f,.95f,.95f);
        camera.transform.LookAt(bounds.center);
        camera.nearClipPlane = size/5000; camera.farClipPlane = size*6;
        EditorSceneManager.SaveScene(scene,path);
        AssetDatabase.SaveAssets();
        Selection.activeObject = surface;
    }
}
