#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/HUD.h"
#include "CoastGeometry.h"
#include "EstuaryGameMode.generated.h"

class UCameraComponent;
class UProceduralMeshComponent;
class UStaticMeshComponent;

UCLASS()
class AEstuaryPawn : public APawn {
    GENERATED_BODY()
public:
    AEstuaryPawn();
    void BeginPlay() override;
    void Tick(float DeltaTime) override;
    void SetupPlayerInputComponent(UInputComponent* Input) override;
    FString Readout() const;
    bool IsReady() const { return bReady; }
private:
    enum class EMode : uint8 { Walk, Swim, Drive, Train };
    void SetMode(EMode Next);
    EMode Mode=EMode::Walk;
    UPROPERTY() TObjectPtr<UCameraComponent> Camera;
    UPROPERTY() TObjectPtr<USceneComponent> WorldOrigin;
    UPROPERTY() TObjectPtr<USceneComponent> Car;
    UPROPERTY() TObjectPtr<USceneComponent> Train;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Beacon;
    UPROPERTY() TObjectPtr<UProceduralMeshComponent> Water;
    FCoastGeometry CoastGeometry,CarGeometry,RailGeometry;
    FVector Position={480,2120,795}, CarPosition={800,1900,622}, PulseOrigin, PulseEnd;
    float Azimuth=-35,Pitch=-9,Forward=0,Side=0,LookX=0,LookY=0,AnalogGas=0,AnalogBrake=0,Speed=0,Heading=0,TravelTime=0,SeaTime=0,PulseAge=10,Depth=0,OpponentTime=0;
    float WheelSpin=0, SteeringAngle=0, SuspensionHeight=0, AxlePitch=0, BodyRoll=0;
    float PreviousTrainX=300;
    int32 Hits=0,Shield=3,Wins=0;
    bool bDive=false,bReady=false,bAtStation=true,bArena=false,bSprint=false;
    void Interact(); void Dive(); void Pulse(); void StartSprint(){bSprint=true;} void EndSprint(){bSprint=false;}
    void ForwardInput(float V){Forward=V;} void SideInput(float V){Side=V;}
    void LookHorizontal(float V){LookX=V;} void LookVertical(float V){LookY=V;}
    void MouseX(float V){Azimuth+=V*.25f;} void MouseY(float V){Pitch=FMath::Clamp(Pitch+V*.25f,-78.f,77.f);}
    void Gas(float V){AnalogGas=V;} void Brake(float V){AnalogBrake=V;}
    float Ground(float X,float Y) const;
    void MakeEnvironment();
    void BuildTerrainExtension();
    void UpdateWaves();
    void Step(float Dt);
};

UCLASS()
class AEstuaryHUD : public AHUD {
    GENERATED_BODY()
public: void DrawHUD() override;
};

UCLASS()
class AEstuaryGameMode : public AGameModeBase {
    GENERATED_BODY()
public:
    AEstuaryGameMode();
};
