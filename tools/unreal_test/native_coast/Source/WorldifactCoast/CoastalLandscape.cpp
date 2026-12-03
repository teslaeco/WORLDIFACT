#include "EstuaryGameMode.h"
#include "ProceduralMeshComponent.h"
#include "Engine/Texture2D.h"
#include "Materials/MaterialInstanceDynamic.h"

namespace {
struct FSurface {
    TArray<FVector> Positions, Normals;
    TArray<FVector2D> UV;
    TArray<int32> Indices;

    void Finish(UProceduralMeshComponent* Component, UMaterialInterface* Material) {
        Component->CreateMeshSection_LinearColor(0,Positions,Indices,Normals,UV,TArray<FLinearColor>(),TArray<FProcMeshTangent>(),false);
        Component->SetMaterial(0,Material);
    }

    void Quad(int32 Index, int32 Stride) {
        Indices.Append({Index,Index+Stride,Index+1,Index+1,Index+Stride,Index+Stride+1});
    }
};

UMaterialInstanceDynamic* Surface(UObject* Owner,FLinearColor Color,float Roughness,const TCHAR* Texture=nullptr) {
    auto* Master=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/CoastMaterials/M_Surface.M_Surface"));
    if (!Master) return nullptr;
    auto* Material=UMaterialInstanceDynamic::Create(Master,Owner);
    Material->SetVectorParameterValue(TEXT("Color"),Color);
    Material->SetScalarParameterValue(TEXT("Roughness"),Roughness);
    if (Texture) {
        const FString Path=FString::Printf(TEXT("/Game/CoastMaterials/%s.%s"),Texture,Texture);
        if(auto* Map=LoadObject<UTexture2D>(nullptr,*Path)) Material->SetTextureParameterValue(TEXT("AlbedoMap"),Map);
    }
    return Material;
}

float Inland(float X,float Y) {
    const float InlandFactor=FMath::SmoothStep(2850.f,14500.f,Y);
    const float Dune=230.f*FMath::Sin(X*.00046f+Y*.00021f)
                     +340.f*FMath::Cos(Y*.00032f-X*.00027f)
                     +115.f*FMath::Sin(X*.00073f-Y*.00015f);
    const float Ridge=FMath::SmoothStep(25000.f,96000.f,Y)*2400.f*(.61f+.36f*FMath::Sin(X*.00007f));
    const float Beach=FMath::Lerp(-380.f,605.f,FMath::SmoothStep(-3650.f,150.f,Y));
    return Beach+InlandFactor*(320.f+Dune+Ridge);
}
}

void AEstuaryPawn::BuildTerrainExtension() {
    auto Section=[this](const TCHAR* Name) {
        auto* Part=NewObject<UProceduralMeshComponent>(this,FName(Name));
        AddInstanceComponent(Part);
        Part->SetupAttachment(WorldOrigin);
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Part->SetCastShadow(false);
        Part->RegisterComponent();
        return Part;
    };

    // A single continuous paved surface with longitudinal UVs avoids the coplanar seams between blocks.
    FSurface Road;
    for(int32 X=-22000;X<=22000;X+=100) {
        const float Mid=Ground(X,1900);
        for(float Off : {-320.f,0.f,320.f}) {
            Road.Positions.Add(FVector(X,1900+Off,Mid-FMath::Abs(Off)*.010f));
            Road.Normals.Add(FVector::UpVector);
            Road.UV.Add(FVector2D(X/420.f,Off/420.f));
        }
        if(X<22000) {
            const int32 I=Road.Positions.Num()-3;
            Road.Quad(I,3);Road.Quad(I+1,3);
        }
    }
    Road.Finish(Section(TEXT("Continuous asphalt")),Surface(this,FLinearColor(.8f,.82f,.80f),.89f,TEXT("RoadAggregate")));

    FSurface Land;
    constexpr int32 Across=200, Deep=132;
    for(int32 J=0;J<=Deep;J++) {
        const float V=float(J)/Deep;
        // Concentrate rows near the existing surveyed headland and place distant dunes toward the horizon.
        const float Y=-9400.f+V*V*340000.f;
        for(int32 I=0;I<=Across;I++) {
            const float T=(I-Across*.5f)/(Across*.5f);
            const float X=FMath::Sign(T)*T*T*350000.f;
            const bool UnderSurvey=FMath::Abs(X)<24900.f && Y<2900;
            float Z=UnderSurvey?Inland(X,Y)-180.f:Inland(X,Y);
            if (Y < -3200.f) {
                Z=23.f-FMath::Min(1000.f,(-3200.f-Y)*.07f+FMath::Max(0.f,-4000.f-Y)*.12f);
                if (Y > -4000.f && FMath::Abs(X)<24900.f) Z-=40.f;
            }
            Land.Positions.Emplace(X,Y,Z);
            Land.Normals.Add(FVector(Inland(X-5,Y)-Inland(X+5,Y),Inland(X,Y-5)-Inland(X,Y+5),10).GetSafeNormal());
            Land.UV.Emplace(X/3000.f,-Y/3000.f);
            if(I<Across&&J<Deep) Land.Quad(J*(Across+1)+I,Across+1);
        }
    }
    Land.Finish(Section(TEXT("Outer headland and distant dunes")),Surface(this,FLinearColor(.50f,.55f,.38f),.9f,TEXT("Sand")));

    FSurface Sea;
    for(int32 J=0;J<=1;J++) for(int32 I=0;I<=1;I++) {
        Sea.Positions.Emplace(I?800000:-800000,J?-5500:-800000,-9);
        Sea.Normals.Add(FVector::UpVector);Sea.UV.Emplace(I,J);
    }
    Sea.Quad(0,2);
    Sea.Finish(Section(TEXT("Distant sea")),Surface(this,FLinearColor(.043,.175,.207),.26f));

    if(auto* SkyMaterial=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/CoastMaterials/M_CoastalSky.M_CoastalSky"))) {
        FSurface Dome;
        constexpr int32 Longitude=112, Latitude=48;
        for(int32 J=0;J<=Latitude;J++) for(int32 I=0;I<=Longitude;I++) {
            const float U=float(I)/Longitude,V=float(J)/Latitude;
            const float Phi=U*2*PI,Theta=V*PI;
            const FVector Normal(FMath::Cos(Phi)*FMath::Sin(Theta),FMath::Sin(Phi)*FMath::Sin(Theta),FMath::Cos(Theta));
            Dome.Positions.Add(Normal*1700000.);Dome.Normals.Add(-Normal);Dome.UV.Emplace(U,V);
            if(I<Longitude && J<Latitude) Dome.Quad(J*(Longitude+1)+I,Longitude+1);
        }
        Dome.Finish(Section(TEXT("Kloppenheim sky panorama")),SkyMaterial);
    }
}
