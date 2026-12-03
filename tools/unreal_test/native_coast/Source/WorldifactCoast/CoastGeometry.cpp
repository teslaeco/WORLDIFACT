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
    TArray<FString> Labels;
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
        if (Model == TEXT("Coast")) {
            const TCHAR* Surface = nullptr;
            if (Label.Contains(TEXT("timber"))) Surface = TEXT("Timber");
            else if (Label.Contains(TEXT("limestone")) || Label.Contains(TEXT("Sandstone"))) Surface = TEXT("Limestone");
            else if (Label.Contains(TEXT("lighthouse render"))) Surface = TEXT("Limewash");
            else if (Label.Contains(TEXT("steel"))) Surface = TEXT("Steel");
            else if (Label.Contains(TEXT("binocular shell"))) Surface = TEXT("Enamel");
            if (Surface) {
                const FString Path = FString::Printf(TEXT("/Game/CoastMaterials/%s.%s"), Surface, Surface);
                BindTexture(M, TEXT("AlbedoMap"), Path);
                M->SetVectorParameterValue(TEXT("Color"), FLinearColor::White);
            }
        }
        Mats.Add(M);
        Labels.Add(Label);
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
            FVector P=ReadVector(File);
            const FVector N=ReadVector(File);
            float U=0,T=0; File<<U<<T;
            const FVector W=P+Pivot;
            if (Name==TEXT("grass")) {
                // Recess existing blades beneath the constructed road and track beds.
                const double Road=1.-FMath::SmoothStep(335.,365.,FMath::Abs(W.Y-1900.));
                const double Track=1.-FMath::SmoothStep(216.,246.,FMath::Abs(W.Y-2700.));
                P.Z-=150.*FMath::Max(Road,Track);
            } else if (Name==TEXT("dune") && W.Y < -3200.) {
                // Continue the photographed beach below the waterline along the playable seabed.
                P.Z=23.-FMath::Min(1000.,(-3200.-W.Y)*.07+FMath::Max(0.,-4000.-W.Y)*.12)-Pivot.Z;
            } else if (Model==TEXT("Coast") && Name!=TEXT("dune")) {
                const float Tile=Labels[Material].Contains(TEXT("steel"))?33.f:Labels[Material].Contains(TEXT("lighthouse render"))?200.f:120.f;
                const FVector A=N.GetAbs();
                if (A.Z>=A.X && A.Z>=A.Y) {U=W.X/Tile;T=W.Y/Tile;}
                else {U=(A.X>A.Y?W.Y:W.X)/Tile;T=-W.Z/Tile;}
            }
            Vertices.Add(P); Normals.Add(N); UV.Emplace(U,T);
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
