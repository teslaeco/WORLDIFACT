#include "EstuaryGameMode.h"
#include "Camera/CameraComponent.h"
#include "Components/InputComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/Canvas.h"
#include "Engine/DirectionalLight.h"
#include "Engine/Engine.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/CommandLine.h"
#include "ProceduralMeshComponent.h"

namespace {
constexpr float SeaZ=16.f;
constexpr float RoadY=1900.f;
constexpr float RailY=2700.f;
constexpr int32 WaterX=88,WaterY=38;
float Sand(float X,float Y) {
    const float x=X*.01f,z=Y*.01f;
    if(z<-32.f) return 23.f-FMath::Min(1000.f,(-32-z)*7.f+FMath::Max(0.f,-40-z)*12.f);
    const float v=-z;
    const float Ridge=.22f+5.9f/(1+FMath::Exp((v-10)/3.3f))+
        .6f*FMath::Sin(x*.21f)*FMath::Sin(v*.17f)*FMath::Exp(-FMath::Square((v-4)/18));
    if(FMath::Abs(x)<3.15f && v>-4.5f && v<18.5f) return 100.f*FMath::Min(Ridge,6.02f-(v+4)*.26f);
    return Ridge*100;
}
float RoadH(float X) { return 12+FMath::Max3(Sand(X,RoadY),Sand(X,RoadY-300),Sand(X,RoadY+300)); }
float RailH(float X) { return 22+FMath::Max(Sand(X,RailY-200),Sand(X,RailY+200)); }
UMaterialInstanceDynamic* Finish(UObject* Owner,FLinearColor C,float Rough=.55f,float Metal=0) {
    auto* Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/CoastMaterials/M_Surface.M_Surface"),nullptr,LOAD_Quiet);
    if(!Base) Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
    auto* M=UMaterialInstanceDynamic::Create(Base,Owner);
    if(M){M->SetVectorParameterValue(TEXT("Color"),C);M->SetScalarParameterValue(TEXT("Roughness"),Rough);M->SetScalarParameterValue(TEXT("Metallic"),Metal);}
    return M;
}
float Wave(float X,float Y,float T) {
    const float Shore=FMath::Clamp((-Y-2850)/1300.f,.0f,1.f);
    return SeaZ+Shore*(19*FMath::Sin(X*.0013f+Y*.0038f+T*1.8f)+7*FMath::Sin(X*.0036f-Y*.0062f+T*2.1f));
}
FVector2D Horizontal(const FVector& P) { return FVector2D(P.X,P.Y); }
}
AEstuaryGameMode::AEstuaryGameMode() { DefaultPawnClass=AEstuaryPawn::StaticClass();HUDClass=AEstuaryHUD::StaticClass(); }

AEstuaryPawn::AEstuaryPawn() {
    PrimaryActorTick.bCanEverTick=true;
    SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Observer")));
    Camera=CreateDefaultSubobject<UCameraComponent>(TEXT("Coastal camera"));Camera->SetupAttachment(RootComponent);Camera->FieldOfView=76;
    WorldOrigin=CreateDefaultSubobject<USceneComponent>(TEXT("Absolute survey origin"));WorldOrigin->SetupAttachment(RootComponent);
    WorldOrigin->SetAbsolute(true,true,true);
    Car=CreateDefaultSubobject<USceneComponent>(TEXT("Estuary GT"));Car->SetupAttachment(WorldOrigin);
    Train=CreateDefaultSubobject<USceneComponent>(TEXT("Solstrand"));Train->SetupAttachment(WorldOrigin);
    Water=CreateDefaultSubobject<UProceduralMeshComponent>(TEXT("Coastal water"));Water->SetupAttachment(WorldOrigin);Water->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    Beacon=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Resonance beacon"));Beacon->SetupAttachment(WorldOrigin);Beacon->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}
void AEstuaryPawn::BeginPlay() {
    Super::BeginPlay();
    WorldOrigin->SetWorldTransform(FTransform::Identity);
    const bool A=CoastGeometry.Load(this,WorldOrigin,TEXT("Coast"));
    const bool B=CarGeometry.Load(this,Car,TEXT("Coupe"));
    const bool C=RailGeometry.Load(this,Train,TEXT("Shuttle"));
    bReady=A&&B&&C;
    MakeEnvironment();
    UE_LOG(LogTemp,Display,TEXT("WORLDIFACT_COAST_READY=%d geometry=%d"),bReady,CoastGeometry.Triangles+CarGeometry.Triangles+RailGeometry.Triangles);
    if(auto* PC=Cast<APlayerController>(GetController())) PC->SetInputMode(FInputModeGameOnly());
}
void AEstuaryPawn::MakeEnvironment() {
    ADirectionalLight* Sun=GetWorld()->SpawnActor<ADirectionalLight>(FVector(4500,1500,6000),FRotator(-31,-57,0));
    if(Sun){
        auto* Light=Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
        Light->SetMobility(EComponentMobility::Movable);Light->SetIntensity(3.6f);
        Light->SetLightColor(FLinearColor(1.f,.89f,.74f));Light->SetAtmosphereSunLight(true);
    }
    auto* Air=NewObject<USkyAtmosphereComponent>(this);
    AddInstanceComponent(Air);Air->SetupAttachment(WorldOrigin);Air->RegisterComponent();
    auto* Sky=NewObject<USkyLightComponent>(this);
    AddInstanceComponent(Sky);Sky->SetupAttachment(WorldOrigin);Sky->SetMobility(EComponentMobility::Movable);Sky->SetIntensity(.85f);Sky->RegisterComponent();Sky->RecaptureSky();
    auto* Fog = NewObject<UExponentialHeightFogComponent>(this);
    AddInstanceComponent(Fog);
    Fog->SetupAttachment(WorldOrigin);
    Fog->SetFogDensity(.004f);
    Fog->SetStartDistance(5500.f);
    Fog->RegisterComponent();
    BuildTerrainExtension();
    UStaticMesh* Cube=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Cube.Cube"));
    auto Layer=[&](FName Name,FLinearColor Colour,float Rough,float Metal){
        auto* ISM=NewObject<UInstancedStaticMeshComponent>(this,Name);
        AddInstanceComponent(ISM);ISM->SetupAttachment(WorldOrigin);ISM->SetStaticMesh(Cube);
        ISM->SetCollisionEnabled(ECollisionEnabled::NoCollision);ISM->SetMaterial(0,Finish(this,Colour,Rough,Metal));ISM->RegisterComponent();return ISM;
    };

    auto* Line=Layer(TEXT("Painted centre line"),FLinearColor(.87,.77,.49),.55,0);
    auto* Rail=Layer(TEXT("Running rails"),FLinearColor(.32,.35,.38),.26,.86);
    auto* Tie=Layer(TEXT("Timber sleepers"),FLinearColor(.14,.083,.051),.87,0);
    auto Place=[](UInstancedStaticMeshComponent* C,float X,float Y,float Z,float L,float W,float H){
        C->AddInstance(FTransform(FRotator::ZeroRotator,FVector(X,Y,Z),FVector(L,W,H)/100));
    };
    for(int X=-11000;X<=12550;X+=200){

        if(X%400==0)Place(Line,X,RoadY,RoadH(X)+3,140,9,2);
        for(float S:{-1.f,1.f}) Place(Rail,X,RailY+S*74,RailH(X)+7,202,7,14);
        for(float O:{-80.f,-20.f,40.f})Place(Tie,X+O,RailY,RailH(X)-6,22,260,13);
    }
    Beacon->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere")));
    Beacon->SetMaterial(0,Finish(this,FLinearColor(.09,.72,.65),.22,.34));Beacon->SetRelativeScale3D(FVector(.60));
    auto* TidalWater=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/CoastMaterials/M_TidalWater.M_TidalWater"));
    Water->SetMaterial(0,TidalWater ? TidalWater : Finish(this,FLinearColor(.026,.177,.186),.16,.22));
    UpdateWaves();
}
void AEstuaryPawn::UpdateWaves() {
    TArray<FVector> Vertices,Normals;TArray<FVector2D> UV;TArray<int32> Indices;
    for(int J=0;J<=WaterY;++J)for(int I=0;I<=WaterX;++I) {
        const float X=FMath::Lerp(-34000.f,34000.f,float(I)/WaterX),Y=FMath::Lerp(-37000.f,-1850.f,float(J)/WaterY);
        const float Z=Wave(X,Y,SeaTime);
        Vertices.Emplace(X,Y,Z);Normals.Add(FVector((Wave(X-1,Y,SeaTime)-Wave(X+1,Y,SeaTime))*.5f,(Wave(X,Y-1,SeaTime)-Wave(X,Y+1,SeaTime))*.5f,1).GetSafeNormal());
        UV.Emplace(I/4.f,J/4.f);
        if(I<WaterX&&J<WaterY){int K=J*(WaterX+1)+I;Indices.Append({K,K+WaterX+1,K+1,K+1,K+WaterX+1,K+WaterX+2});}
    }
    if(Water->GetNumSections()==0)Water->CreateMeshSection_LinearColor(0,Vertices,Indices,Normals,UV,TArray<FLinearColor>(),TArray<FProcMeshTangent>(),false);
    else Water->UpdateMeshSection_LinearColor(0,Vertices,Normals,UV,TArray<FLinearColor>(),TArray<FProcMeshTangent>());
}
float AEstuaryPawn::Ground(float X,float Y) const {
    if(FMath::Abs(X)<287 && Y>=400 && Y<=1010)return 634;
    if(FMath::Abs(X)<287 && Y<400 && Y>-1800)return FMath::Max(Sand(X,Y),630.f-FMath::FloorToFloat((400-Y)/61)*15.9f);
    if(FMath::Abs(Y-RoadY)<335)return RoadH(X);
    if(FMath::Abs(Y-RailY)<260)return RailH(X);
    return Sand(X,Y);
}
void AEstuaryPawn::SetMode(EMode Next) {
    if (Mode == Next) return;
    Mode = Next;
    UE_LOG(LogTemp,Display,TEXT("WORLDIFACT_MODE %s x=%.1f y=%.1f"), *Readout(), Position.X, Position.Y);
}

void AEstuaryPawn::Interact() {
    if(Mode==EMode::Drive){if(FMath::Abs(Speed)>200)return;Position=CarPosition+FVector(0,-306,0);SetMode(EMode::Walk);return;}
    if(Mode==EMode::Train){if(!bAtStation)return;Position=Train->GetComponentLocation()+FVector(0,-330,0);SetMode(EMode::Walk);return;}
    const auto P=Horizontal(Position);
    const float CarDistance=FVector2D::Distance(P,Horizontal(CarPosition));
    const float TrainDistance=FVector2D::Distance(P,Horizontal(Train->GetComponentLocation()));
    const bool TrainAvailable=bAtStation && TrainDistance<555;
    if(CarDistance<580 && (!TrainAvailable || CarDistance<=TrainDistance)){SetMode(EMode::Drive);Azimuth=Heading;return;}
    if(TrainAvailable){SetMode(EMode::Train);return;}
    if(FVector2D::Distance(P,Horizontal(Beacon->GetComponentLocation()))<1450){bArena=!bArena;Hits=0;Shield=3;OpponentTime=4;}
}
void AEstuaryPawn::Dive(){
    if (Mode != EMode::Swim) return;
    bDive = !bDive;
    UE_LOG(LogTemp,Display,TEXT("WORLDIFACT_WATER %s"), *Readout());
}
void AEstuaryPawn::Pulse(){
    if(!bArena||PulseAge<.3f)return;
    PulseAge=0;PulseOrigin=Camera->GetComponentLocation();const FVector Target=Beacon->GetComponentLocation();
    const FVector Aim=Camera->GetForwardVector();PulseEnd=PulseOrigin+Aim*2600;
    if(FVector::DotProduct((Target-PulseOrigin).GetSafeNormal(),Aim)>.947&&FVector::Dist(Target,PulseOrigin)<2500){
        PulseEnd=Target;if(++Hits==3){++Wins;bArena=false;}
    }
}
void AEstuaryPawn::Step(float Dt) {
    TravelTime+=Dt;SeaTime+=Dt;PulseAge+=Dt;
    const float Phase=FMath::Fmod(TravelTime,100.f),Leg=FMath::Fmod(Phase,50.f);
    bAtStation=Leg<10;
    const float Trip=bAtStation?0:(1-FMath::Cos((Leg-10)/40*PI))*.5f;
    const float TrainX=Phase<50?FMath::Lerp(300.f,11500.f,Trip):FMath::Lerp(11500.f,300.f,Trip);
    Train->SetWorldLocationAndRotation(FVector(TrainX,RailY,RailH(TrainX)+14),FRotator(0,90,0));
    const float RailDelta = TrainX - PreviousTrainX;
    if (!FMath::IsNearlyZero(RailDelta)) {
        for (const auto& Part : RailGeometry.Parts) {
            if (Part.Key.StartsWith(TEXT("Wheelset_"))) {
                Part.Value->AddLocalRotation(FQuat(FVector::ForwardVector, -RailDelta/43.f));
            }
        }
    }
    PreviousTrainX = TrainX;
    Beacon->SetWorldLocation(FVector(-500+100*FMath::Sin(SeaTime*.55),800+75*FMath::Sin(SeaTime*.39),Ground(-500,800)+220+30*FMath::Sin(SeaTime*1.45)));
    Azimuth+=LookX*100*Dt;Pitch=FMath::Clamp(Pitch+LookY*77*Dt,-78.f,77.f);
    if(Mode==EMode::Drive){
        float Throttle=FMath::Max(AnalogGas,FMath::Max(0.f,Forward)),Stop=FMath::Max(AnalogBrake,FMath::Max(0.f,-Forward));
        Speed=FMath::Clamp(Speed+Dt*(730*Throttle-(Speed>10?1300:300)*Stop),-450.f,2400.f)*FMath::Exp(-Dt*((Throttle||Stop)?.12f:.46f));
        Heading+=Side*FMath::Min(82.f,FMath::Abs(Speed)*.13f)*FMath::Sign(Speed)*Dt;
        CarPosition+=FRotator(0,Heading,0).Vector()*Speed*Dt;
        if(FMath::Abs(CarPosition.Y-RoadY)>425 || FMath::Abs(CarPosition.X)>10000)Speed*=FMath::Exp(-12*Dt);
        CarPosition.Y=FMath::Clamp(CarPosition.Y,RoadY-425,RoadY+425);CarPosition.X=FMath::Clamp(CarPosition.X,-10000.,10000.);
        Position=CarPosition;
        Azimuth=Heading;
        WheelSpin = FMath::Fmod(WheelSpin-Speed*Dt/34.f, 2.f*PI);
        SteeringAngle = FMath::FInterpTo(SteeringAngle, Side*27.f, Dt, 8.f);
        for (const auto& Part : CarGeometry.Parts) {
            if (!Part.Key.StartsWith(TEXT("Wheel_"))) continue;
            const float Steer = Part.Key.StartsWith(TEXT("Wheel_F")) ? SteeringAngle : 0.f;
            Part.Value->SetRelativeRotation(FQuat(FVector::UpVector, FMath::DegreesToRadians(Steer)) *
                                            FQuat(FVector::ForwardVector, WheelSpin));
        }
    } else if(Mode==EMode::Train)Position=Train->GetComponentLocation();
    else {
        const FVector Ahead=FRotator(0,Azimuth,0).Vector();
        const FVector Move=(Ahead*Forward+FVector(-Ahead.Y,Ahead.X,0)*Side).GetClampedToMaxSize(1);
        const FVector Next=Position+Move*(Mode==EMode::Swim?300:(bSprint?780:440))*Dt;
        auto Free=[](float X,float Y){return FMath::Square(X+1300)+FMath::Square(Y-200)>FMath::Square(279.f)&&!(X>760&&X<1640&&Y>-2970&&Y<-2030);};
        if(Free(Next.X,Position.Y))Position.X=FMath::Clamp(Next.X,-9800.,9800.);
        if(Free(Position.X,Next.Y))Position.Y=FMath::Clamp(Next.Y,-9500.,2950.);
        const float Floor=Ground(Position.X,Position.Y);
        SetMode(SeaZ-Floor>(Mode==EMode::Swim?68:86)?EMode::Swim:EMode::Walk);
        if(Mode==EMode::Swim){Depth=FMath::FInterpTo(Depth,bDive?FMath::Clamp(SeaZ-Floor-36.f,0.f,420.f):0.f,Dt,2.2f);Position.Z=Wave(Position.X,Position.Y,SeaTime)+24-Depth;}
        else {Position.Z=Floor+162;bDive=false;Depth=0;}
    }
    // Fit the chassis to its front and rear contact heights and damp the lean.
    const float Run = FMath::Cos(FMath::DegreesToRadians(Heading))*135.f;
    const float Front = RoadH(CarPosition.X+Run), Rear = RoadH(CarPosition.X-Run);
    const float TargetHeight = (Front+Rear)*.5f;
    SuspensionHeight = SuspensionHeight==0 ? TargetHeight : FMath::FInterpTo(SuspensionHeight,TargetHeight,Dt,11.f);
    AxlePitch = FMath::FInterpTo(AxlePitch,FMath::RadiansToDegrees(FMath::Atan2(Front-Rear,270.f)),Dt,9.f);
    const float Lean = Mode==EMode::Drive ? -Side*FMath::Clamp(FMath::Abs(Speed)/1500.f,0.f,1.f)*2.2f : 0.f;
    BodyRoll = FMath::FInterpTo(BodyRoll,Lean,Dt,6.f);
    CarPosition.Z=SuspensionHeight;
    Car->SetWorldLocationAndRotation(CarPosition,FRotator(BodyRoll,Heading+90,-AxlePitch));
    FVector Eye=Position;
    if(Mode==EMode::Drive){Eye=CarPosition-FRotator(0,Heading,0).Vector()*510+FVector(0,0,233);}
    if(Mode==EMode::Train){Eye=Train->GetComponentLocation()+FVector(0,-580,425);}
    SetActorLocationAndRotation(Eye,FRotator(Mode==EMode::Train?-15:(Mode==EMode::Drive?-12:Pitch),Mode==EMode::Train?73:Azimuth,0));
    Camera->PostProcessBlendWeight=Mode==EMode::Swim&&Depth>45?1:0;
    Camera->PostProcessSettings.bOverride_SceneColorTint=true;
    Camera->PostProcessSettings.SceneColorTint=FLinearColor(.34,.73,.80);
    if(PulseAge<.22)DrawDebugLine(GetWorld(),PulseOrigin,PulseEnd,FColor(87,238,216),false,0,0,7);
    if(bArena){
        OpponentTime-=Dt;
        if(OpponentTime<.43)DrawDebugSphere(GetWorld(),Beacon->GetComponentLocation(),54,12,FColor::Orange,false,0,0,4);
        if(OpponentTime<=0){if((FMath::Abs(Side)+FMath::Abs(Forward))<.25f && FVector::Dist(Beacon->GetComponentLocation(),Position)<1450){if(--Shield<=0)bArena=false;}OpponentTime=3.2;}
    }
}
void AEstuaryPawn::Tick(float DeltaTime) {
    Super::Tick(DeltaTime);
    // Bound integral at long frame stalls; split any accepted frame into small physical substeps.
    for(float Remaining=FMath::Min(DeltaTime,.2f);Remaining>0;){
        const float Dt=FMath::Min(Remaining,1.f/60);Step(Dt);Remaining-=Dt;
    }
    if(FMath::FloorToInt(SeaTime*12)!=FMath::FloorToInt((SeaTime-DeltaTime)*12))UpdateWaves();
}
void AEstuaryPawn::SetupPlayerInputComponent(UInputComponent* In) {
    Super::SetupPlayerInputComponent(In);
    In->BindAxis("Forward",this,&AEstuaryPawn::ForwardInput);In->BindAxis("Side",this,&AEstuaryPawn::SideInput);
    In->BindAxis("LookX",this,&AEstuaryPawn::LookHorizontal);In->BindAxis("LookY",this,&AEstuaryPawn::LookVertical);
    In->BindAxis("MouseX",this,&AEstuaryPawn::MouseX);In->BindAxis("MouseY",this,&AEstuaryPawn::MouseY);
    In->BindAxis("Gas",this,&AEstuaryPawn::Gas);In->BindAxis("Brake",this,&AEstuaryPawn::Brake);
    In->BindAction("Use",IE_Pressed,this,&AEstuaryPawn::Interact);
    In->BindAction("Dive",IE_Pressed,this,&AEstuaryPawn::Dive);
    In->BindAction("Pulse",IE_Pressed,this,&AEstuaryPawn::Pulse);
    In->BindAction("Sprint",IE_Pressed,this,&AEstuaryPawn::StartSprint);In->BindAction("Sprint",IE_Released,this,&AEstuaryPawn::EndSprint);
}
FString AEstuaryPawn::Readout()const {
    const TCHAR* State=Mode==EMode::Drive?TEXT("Driving"):Mode==EMode::Train?TEXT("On the solar shuttle"):Mode==EMode::Swim?(bDive?TEXT("Diving"):TEXT("Swimming")):TEXT("On foot");
    return FString::Printf(TEXT("%s   |   %.0f km/h   |   Signal %d/3   Shield %d   Wins %d"),State,Mode==EMode::Drive?FMath::Abs(Speed)*.036f:0.f,Hits,Shield,Wins);
}
void AEstuaryHUD::DrawHUD(){
    Super::DrawHUD();auto* P=Cast<AEstuaryPawn>(GetOwningPawn());if(!P||!Canvas)return;
    DrawText(TEXT("WORLDIFACT   /   Estuary coast"),FLinearColor::White,24,20,nullptr,1.32);
    DrawText(P->Readout(),FLinearColor(.67,.91,.84),24,50);
    DrawText(TEXT("WASD / left stick: move   Mouse / right stick: look   E / A: enter or interact   Space / B: dive   LMB / X: pulse"),FLinearColor::White,24,Canvas->SizeY-40);
    if(!P->IsReady())DrawText(TEXT("Coastal assets failed to load"),FLinearColor::Red,24,83);
}
