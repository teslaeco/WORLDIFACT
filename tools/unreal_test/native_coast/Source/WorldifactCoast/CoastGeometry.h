#pragma once
#include "CoreMinimal.h"
class UProceduralMeshComponent;
class USceneComponent;
class AActor;

struct FCoastGeometry {
    // Parts provide wheel-local origins so rotation never moves the axle itself.
    TMap<FString, UProceduralMeshComponent*> Parts;
    int32 Triangles = 0;
    bool Load(AActor* Owner, USceneComponent* Parent, const FString& Model);
};
