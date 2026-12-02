#include "CoastGeometry.h"
#include "ProceduralMeshComponent.h"
#include "GameFramework/Actor.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/Texture2D.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/MemoryReader.h"

namespace {
bool ReadName(FMemoryReader& File, FString& Result) {
    uint32 Size=0; File << Size;
    if (Size==0 || Size>2048 || File.Tell()+Size>File.TotalSize()) return false;
    TArray<ANSICHAR> Bytes;
    Bytes.SetNumUninitialized(Size+1);
    File.Serialize(Bytes.GetData(),Size); Bytes[Size]=0;
    Result=UTF8_TO_TCHAR(Bytes.GetData());
    return !File.IsError();
}

FVector ReadVector(FMemoryReader& File) {
    float X=0,Y=0,Z=0; File<<X<<Y<<Z; return FVector(X,Y,Z);
}

void BindTexture(UMaterialInstanceDynamic* Mat, const TCHAR* Parameter, const FString& Asset) {
    if (UTexture2D* T=LoadObject<UTexture2D>(nullptr,*Asset,nullptr,LOAD_Quiet)) {
        Mat->SetTextureParameterValue(Parameter,T);
    }
}
}

bool FCoastGeometry::Load(AActor* Owner,USceneComponent* Parent,const FString& Model) {
    TArray<uint8> Bytes;
    if (!FFileHelper::LoadFileToArray(Bytes,*(FPaths::ProjectContentDir()/TEXT("Geometry")/(Model+TEXT(".wfc"))))) return false;
    FMemoryReader File(Bytes);
    char Magic[4]; File.Serialize(Magic,4);
    if (FMemory::Memcmp(Magic,"WFC2",4)!=0) return false;
    uint32 Count=0; File<<Count;
    if (!Count || Count>512) return false;
    UMaterialInterface* Master=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/CoastMaterials/M_Surface.M_Surface"),nullptr,LOAD_Quiet);
    if (!Master) Master=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    if (!Master) return false;
    TArray<UMaterialInstanceDynamic*> Mats;
    for (uint32 K=0;K<Count;++K) {
        FString Label; if (!ReadName(File,Label)) return false;
        FVector RGB=ReadVector(File); float Alpha=1,Metal=0,Rough=1; File<<Alpha<<Metal<<Rough;
        FVector Glow=ReadVector(File);
        auto* M=UMaterialInstanceDynamic::Create(Master,Owner);
        const FLinearColor Base(RGB.X,RGB.Y,RGB.Z,Alpha);
        M->SetVectorParameterValue(TEXT("Color"),Base); M->SetScalarParameterValue(TEXT("Metallic"),Metal);
        M->SetScalarParameterValue(TEXT("Roughness"),Rough);
        M->SetVectorParameterValue(TEXT("Emission"),FLinearColor(Glow.X,Glow.Y,Glow.Z,1));
        // The authoring manifest supplies a source texture name independent of asset display names.
        if(Model==TEXT("Coast") && (Label.Contains(TEXT("sand"),ESearchCase::IgnoreCase) || Label.Contains(TEXT("dune"),ESearchCase::IgnoreCase))) {
            BindTexture(M,TEXT("AlbedoMap"),TEXT("/Game/CoastMaterials/Sand.Sand"));
            BindTexture(M,TEXT("NormalMap"),TEXT("/Game/CoastMaterials/SandNormal.SandNormal"));
            BindTexture(M,TEXT("RoughnessMap"),TEXT("/Game/CoastMaterials/SandRough.SandRough"));
            M->SetVectorParameterValue(TEXT("Color"),FLinearColor::White);
        } else if(Model!=TEXT("Coast")){
            FString Clean=Label.Replace(TEXT(" "),TEXT("_")).Replace(TEXT("-"),TEXT("_"));
            const FString Tex=TEXT("T_")+Model+TEXT("_")+Clean;
            BindTexture(M,TEXT("RoughnessMap"),TEXT("/Game/CoastMaterials/")+Tex+TEXT(".")+Tex);
        }
        Mats.Add(M);
    }
    File<<Count; if (!Count || Count>65536) return false;
    for (uint32 K=0;K<Count;++K) {
        FString Name; if (!ReadName(File,Name)) return false;
        uint32 Material=0,VCount=0,ICount=0; File<<Material;
        FVector Pivot=ReadVector(File); File<<VCount<<ICount;
        if (!Mats.IsValidIndex(Material)||VCount>3000000 || ICount>12000000 || ICount%3 ||
            File.Tell()+int64(VCount)*32+int64(ICount)*4>File.TotalSize()) return false;
        TArray<FVector> Vertices,Normals; TArray<FVector2D> UV;
        Vertices.Reserve(VCount); Normals.Reserve(VCount); UV.Reserve(VCount);
        for(uint32 V=0;V<VCount;++V) {
            Vertices.Add(ReadVector(File)); Normals.Add(ReadVector(File));float U=0,T=0;File<<U<<T; UV.Emplace(U,T);
        }
        TArray<int32> Indices; Indices.SetNumUninitialized(ICount);File.Serialize(Indices.GetData(),int64(ICount)*4);
        for(int32 I:Indices) if(I<0 || uint32(I)>=VCount) return false;
        UProceduralMeshComponent*& Component=Parts.FindOrAdd(Name);
        if (!Component) {
            Component=NewObject<UProceduralMeshComponent>(Owner);
            Owner->AddInstanceComponent(Component); Component->SetupAttachment(Parent);Component->SetRelativeLocation(Pivot);
            Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);Component->RegisterComponent();
        }
        const int32 Section=Component->GetNumSections();
        Component->CreateMeshSection_LinearColor(Section,Vertices,Indices,Normals,UV,TArray<FLinearColor>(),TArray<FProcMeshTangent>(),false);
        Component->SetMaterial(Section,Mats[Material]); Triangles+=ICount/3;
    }
    UE_LOG(LogTemp,Display,TEXT("WORLDIFACT_MODEL %s triangles=%d parts=%d"),*Model,Triangles,Parts.Num());
    return !File.IsError() && File.AtEnd();
}
