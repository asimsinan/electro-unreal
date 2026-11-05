#include "ElectroGameMode.h"
#include "Components/InputComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Camera/CameraComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "Animation/AnimationAsset.h"
#include "Engine/SkeletalMesh.h"
#include "ReferenceSkeleton.h"
#include "GameFramework/FloatingPawnMovement.h"
#include "ElectroFleet.h"
#include "ElectroHUD.h"
#include "ElectroStreet.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerStart.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Engine/Engine.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/KismetRenderingLibrary.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/Canvas.h"
#include "CanvasItem.h"
#include "Materials/MaterialInstanceDynamic.h"

// the one actor of a kind in the world (the crowd, the traffic), looked up once
template <class T> static T* The(UWorld* World)
{
	static TWeakObjectPtr<T> Found;
	if (!Found.IsValid() && World)
	{
		TActorIterator<T> It(World);
		Found = It ? *It : nullptr;
	}
	return Found.Get();
}

AElectroFlyPawn::AElectroFlyPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	if (UStaticMeshComponent* Mesh = GetMeshComponent())
	{
		Mesh->SetVisibility(false);
		Mesh->SetCastShadow(false);
		Mesh->bAffectDistanceFieldLighting = false;
	}
	// the camera on a spring arm: zero long through the eyes and in flight, behind the shoulders in the third person
	// (shortened where a wall comes between)
	Arm = CreateDefaultSubobject<USpringArmComponent>(TEXT("Arm"));
	Arm->SetupAttachment(RootComponent);
	Arm->TargetArmLength = 0.f;
	Arm->bUsePawnControlRotation = true;
	Arm->bDoCollisionTest = true;
	Arm->ProbeSize = 12.f;
	Cam = CreateDefaultSubobject<UCameraComponent>(TEXT("Cam"));
	Cam->SetupAttachment(Arm, USpringArmComponent::SocketName);
	Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(RootComponent);
	Body->SetRelativeLocation(FVector(0.f, 0.f, -165.f));  // the feet on the ground under the eyes
	Body->SetUsingAbsoluteRotation(true);
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->SetVisibility(false);
}

void AElectroFlyPawn::BeginPlay()
{
	Super::BeginPlay();
	// the player's body and its idle, walk and run (import_street.py: /Game/Player)
	if (USkeletalMesh* SK = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Player/SK_Player.SK_Player")))
	{
		Body->SetSkeletalMesh(SK);
		Body->SetAnimationMode(EAnimationMode::AnimationSingleNode);
	}
	const TCHAR* Names[3] = {TEXT("/Game/Player/A_Idle.A_Idle"), TEXT("/Game/Player/A_Walk.A_Walk"), TEXT("/Game/Player/A_Run.A_Run")};
	Skin = Body;
	// a MetaHuman of its own when built (make_player_mh.py: fair, blond, a little muscular, beardless; else Bruce), with
	// MetaHuman Creator's idle, walk and run; carried by Body (both meshes face +y)
	UClass* MH = LoadClass<AActor>(nullptr, TEXT("/Game/MetaHumans/Player/MH_Player/BP_MH_Player.BP_MH_Player_C"));  // (make_player_mh.py)
	if (!MH)
	{
		MH = LoadClass<AActor>(nullptr, TEXT("/Game/MetaHumans/Bruce/MH_Bruce/BP_MH_Bruce.BP_MH_Bruce_C"));
	}
	if (MH)
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		P.Owner = this;
		Person = GetWorld()->SpawnActor<AActor>(MH, FTransform::Identity, P);
	}
	TArray<USkeletalMeshComponent*> Skins;
	if (Person)
	{
		Person->GetComponents(Skins);
	}
	for (USkeletalMeshComponent* K : Skins)
	{
		if (K->GetFName() == TEXT("Body"))
		{
			Person->SetActorEnableCollision(false);
			Person->AttachToComponent(Body, FAttachmentTransformRules::SnapToTargetNotIncludingScale);
			Skin = K;
			Skin->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			// shoes on the bare feet: the downloaded pair (prep_shoes.py, import_shoes.py), else make_shoe.py's on both; each
			// on its foot bone, placed from the reference pose: on the ground under the ankle, its toe towards the ball of
			// the foot, its sole flat
			UStaticMesh* Simple = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Player/Shoe/shoe/StaticMeshes/shoe.shoe"));
			UStaticMesh* Pair[2] = {LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Player/ShoeSF/shoes/StaticMeshes/shoe_l.shoe_l")),
				LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Player/ShoeSF/shoes/StaticMeshes/shoe_r.shoe_r"))};
			if ((Simple || (Pair[0] && Pair[1])) && K->GetSkeletalMeshAsset())
			{
				const FReferenceSkeleton& Ref = K->GetSkeletalMeshAsset()->GetRefSkeleton();
				auto InMesh = [&Ref](FName Bone)
				{
					FTransform T = FTransform::Identity;
					for (int32 i = Ref.FindBoneIndex(Bone); i != INDEX_NONE; i = Ref.GetParentIndex(i))
					{
						T = T * Ref.GetRefBonePose()[i];
					}
					return T;
				};
				for (int32 Si = 0; Si < 2; ++Si)
				{
					const TCHAR* Side = Si == 0 ? TEXT("l") : TEXT("r");
					UStaticMesh* Shoe = Pair[0] && Pair[1] ? Pair[Si] : Simple;
					const FName Foot(*FString::Printf(TEXT("foot_%s"), Side)), Ball(*FString::Printf(TEXT("ball_%s"), Side));
					if (Ref.FindBoneIndex(Foot) == INDEX_NONE || Ref.FindBoneIndex(Ball) == INDEX_NONE)
					{
						continue;
					}
					const FTransform F = InMesh(Foot), B = InMesh(Ball);
					FVector Toe = B.GetLocation() - F.GetLocation();
					Toe.Z = 0.f;
					const FTransform OnGround(FRotationMatrix::MakeFromXZ(Toe.GetSafeNormal(), FVector::UpVector).ToQuat(), FVector(F.GetLocation().X, F.GetLocation().Y, 0.f));
					UStaticMeshComponent* S = NewObject<UStaticMeshComponent>(this);
					S->SetStaticMesh(Shoe);
					S->SetCollisionEnabled(ECollisionEnabled::NoCollision);
					S->SetupAttachment(K, Foot);
					S->RegisterComponent();
					S->SetRelativeTransform(OnGround.GetRelativeTransform(F));
					Shoes.Add(S);
				}
			}
			Names[0] = TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Stand_Idle_Loop.AS_MH_Neutral_Stand_Idle_Loop");
			Names[1] = TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Walk_Loop_F.AS_MH_Neutral_Walk_Loop_F");
			Names[2] = TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Run_Loop_F.AS_MH_Neutral_Run_Loop_F");
		}
	}
	if (Person && Skin == Body)
	{
		Person->Destroy();
		Person = nullptr;
	}
	for (int32 i = 0; i < 3; ++i)
	{
		Anims[i] = LoadObject<UAnimationAsset>(nullptr, Names[i]);
	}
	UpdateView();
}

void AElectroFlyPawn::UpdateView()
{
	const bool bBehind = bWalk && bThird && Body->GetSkeletalMeshAsset();
	Arm->TargetArmLength = bBehind ? 380.f : 0.f;
	Arm->SocketOffset = bBehind ? FVector(0.f, 35.f, 40.f) : FVector::ZeroVector;  // over the right shoulder
	Show(bBehind);
	Gait = -1;
}

void AElectroFlyPawn::Show(bool bOn)
{
	bShown = bOn;
	Body->SetVisibility(bOn && !Person);
	if (Person)
	{
		Person->SetActorHiddenInGame(!bOn);
	}
	for (UStaticMeshComponent* S : Shoes)
	{
		S->SetVisibility(bOn);
	}
}

void AElectroFlyPawn::Cockpit(bool bOn)
{
	bCockpit = bOn;
	AElectroFleet* F = Fleet();
	UStaticMeshComponent* T = F && DriveVi >= 0 ? F->TruckOf(DriveVi) : nullptr;
	if (bOn && T && F->bOwnCab)  // the model's own cab: only its navigation screen gets the live picture
	{
		if (!NavRT)
		{
			ClusterRT = UKismetRenderingLibrary::CreateRenderTarget2D(this, 1200, 400, RTF_RGBA8_SRGB, FLinearColor::Black);
			NavRT = UKismetRenderingLibrary::CreateRenderTarget2D(this, 1000, 620, RTF_RGBA8_SRGB, FLinearColor::Black);
		}
		const int32 NavSlot = T->GetMaterialIndex(TEXT("cab_nav"));
		if (NavSlot != INDEX_NONE)
		{
			if (UMaterialInstanceDynamic* M = T->CreateDynamicMaterialInstance(NavSlot))
			{
				M->SetTextureParameterValue(TEXT("Screen"), NavRT);
			}
		}
	}
	else if (bOn && T && !Dash)  // the cab (make_cab.py: the dashboard with its screens, the seats, the console, the door panels,
	{                       // the headliner; in the van's own frame) and the steering wheel before the left seat
		Dash = NewObject<UStaticMeshComponent>(this);
		Dash->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Fleet/Cab/cab/StaticMeshes/cab.cab")));
		SteeringWheel = NewObject<UStaticMeshComponent>(this);
		SteeringWheel->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Fleet/Cab/steering/StaticMeshes/steering.steering")));
		for (UStaticMeshComponent* C : {Dash.Get(), SteeringWheel.Get()})
		{
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			C->SetCastShadow(false);
			C->RegisterComponent();
		}
		ClusterRT = UKismetRenderingLibrary::CreateRenderTarget2D(this, 1200, 400, RTF_RGBA8_SRGB, FLinearColor::Black);
		if (UMaterialInstanceDynamic* M = Dash->CreateDynamicMaterialInstance(Dash->GetMaterialIndex(TEXT("cab_cluster"))))
		{
			M->SetTextureParameterValue(TEXT("Screen"), ClusterRT);
		}
		NavRT = UKismetRenderingLibrary::CreateRenderTarget2D(this, 1000, 620, RTF_RGBA8_SRGB, FLinearColor::Black);
		if (UMaterialInstanceDynamic* M = Dash->CreateDynamicMaterialInstance(Dash->GetMaterialIndex(TEXT("cab_nav"))))
		{
			M->SetTextureParameterValue(TEXT("Screen"), NavRT);
		}
	}
	if (Dash && T)
	{
		Dash->AttachToComponent(T, FAttachmentTransformRules::KeepRelativeTransform);
		Dash->SetRelativeTransform(FTransform::Identity);
		SteeringWheel->AttachToComponent(T, FAttachmentTransformRules::KeepRelativeTransform);
		SteeringWheel->SetRelativeLocation(FVector(222.f, -45.f, 158.f));
		SteeringWheel->SetRelativeScale3D(FVector::OneVector);
	}
	for (UStaticMeshComponent* C : {Dash.Get(), SteeringWheel.Get()})
	{
		if (C)
		{
			C->SetVisibility(bOn && T);
		}
	}
}

void AElectroFlyPawn::DrawNav()
{
	// the cab's navigation screen (1000 x 620), live: across the top the next turn (an arrow, how far, which way) and
	// the stop it leads to; under it the city map round the van (north up, 500 m across, more of it ahead), the way
	// to the stop along the route in the van's colour, the stop, the van an arrow on its heading; at the foot the
	// player's own count and the day's
	AElectroFleet* F = Fleet();
	AElectroHUD* H = Hud();
	if (!NavRT || !F || DriveVi < 0)
	{
		return;
	}
	UKismetRenderingLibrary::ClearRenderTarget2D(this, NavRT, FLinearColor(.006f, .008f, .014f, 1.f));
	UCanvas* C = nullptr;
	FVector2D Size;
	FDrawToRenderTargetContext Ctx;
	UKismetRenderingLibrary::BeginDrawCanvasToRenderTarget(this, NavRT, C, Size, Ctx);
	if (!C)
	{
		return;
	}
	UFont* Font = GEngine->GetLargeFont();
	auto Text = [&](const FString& S, const FVector2D& At, float Scale, const FLinearColor& Col, bool bCentre = false)
	{
		FCanvasTextItem It(At, FText::FromString(S), Font, Col);
		It.Scale = FVector2D(Scale, Scale);
		It.bCentreX = bCentre;
		C->DrawItem(It);
	};
	auto Box = [&](float X, float Y, float W, float Hh, const FLinearColor& Col)
	{
		FCanvasTileItem It(FVector2D(X, Y), FVector2D(W, Hh), Col);
		It.BlendMode = SE_BLEND_Translucent;
		C->DrawItem(It);
	};
	auto Line = [&](const FVector2D& A, const FVector2D& B, float Thick, const FLinearColor& Col)
	{
		FCanvasLineItem It(A, B);
		It.LineThickness = Thick;
		It.SetColor(Col);
		C->DrawItem(It);
	};
	auto Tri = [&](const FVector2D& A, const FVector2D& B, const FVector2D& Cc, const FLinearColor& Col)
	{
		FCanvasTriangleItem It(A, B, Cc, GWhiteTexture);
		It.SetColor(Col);
		C->DrawItem(It);
	};
	auto Metres = [](float M) { return M < 1000.f ? FString::Printf(TEXT("%d m"), FMath::RoundToInt(M / 10.f) * 10) : FString::Printf(TEXT("%.1f km"), M / 1000.f).Replace(TEXT("."), TEXT(",")); };
	const float Top = 130.f, Foot = 54.f, AreaH = Size.Y - Top - Foot;
	const AElectroFleet::FVehicle& V = F->Vehicles()[DriveVi];
	const FVector2D Van(DrivePos), Fwd(FMath::Cos(FMath::DegreesToRadians(DriveYaw)), FMath::Sin(FMath::DegreesToRadians(DriveYaw)));
	// the map
	const float Width = 50000.f, Scale = Size.X / Width, WidthV = AreaH / Scale;
	const FVector2D Mid = Van + Fwd * Width * .16f;
	const FVector2D AreaMid(Size.X * .5f, Top + AreaH * .5f);
	auto ToScreen = [&](const FVector2D& W) { return AreaMid + (W - Mid) * Scale; };
	float MX0 = 0.f, MY0 = 0.f, MSpan = 1.f;
	if (UTexture2D* Map = H ? H->MapTexture(MX0, MY0, MSpan) : nullptr)
	{
		const FVector2D UV0((Mid.X - Width * .5f - MX0) / MSpan, (Mid.Y - WidthV * .5f - MY0) / MSpan);
		FCanvasTileItem It(FVector2D(0.f, Top), Map->GetResource(), FVector2D(Size.X, AreaH), UV0, UV0 + FVector2D(Width, WidthV) / MSpan, FLinearColor(.62f, .64f, .7f));
		It.BlendMode = SE_BLEND_Opaque;
		C->DrawItem(It);
	}
	const FLinearColor Col = V.Colour;
	const AElectroFleet::FNode* Goal = F->DriverGoal();
	if (Goal && V.Samples.IsValidIndex(F->GuideFrom()) && V.Samples.IsValidIndex(F->GuideTo()))
	{
		FVector2D Last = Van;
		for (int32 k = F->GuideFrom() + 1; k <= F->GuideTo(); ++k)
		{
			const FVector2D P(V.Samples[k].P);
			if (FVector2D::Distance(P, Last) > 300.f || k == F->GuideTo())
			{
				Line(ToScreen(Last), ToScreen(P), 12.f, Col);
				Last = P;
			}
		}
		const FVector2D G = ToScreen(FVector2D(Goal->Kerb.Z != 0.f ? Goal->Kerb : Goal->Pos));
		FCanvasNGonItem Ring(G, FVector2D(19.f, 19.f), 24, FLinearColor::White);
		C->DrawItem(Ring);
		FCanvasNGonItem Dot(G, FVector2D(14.f, 14.f), 24, Goal->Kind == 'c' ? FLinearColor(.2f, .45f, 1.f) : Goal->Kind == 's' ? FLinearColor(.1f, .75f, .3f) : FLinearColor(.1f, .14f, .4f));
		C->DrawItem(Dot);
	}
	{  // the van: an arrow on its heading, white edged
		const FVector2D P = ToScreen(Van), Side(-Fwd.Y, Fwd.X);
		Tri(P + Fwd * 30.f, P - Fwd * 18.f + Side * 21.f, P - Fwd * 18.f - Side * 21.f, FLinearColor::White);
		Tri(P + Fwd * 22.f, P - Fwd * 12.f + Side * 14.f, P - Fwd * 12.f - Side * 14.f, Col);
	}
	// the bar: the turn
	Box(0.f, 0.f, Size.X, Top, FLinearColor(.02f, .025f, .04f, 1.f));
	const int32 Side = F->TurnSide();
	const bool bTurn = Goal && Side != 0 && F->TurnM() >= 0.f && F->TurnM() < F->GoalM();
	{
		const FVector2D O(70.f, 98.f);  // the arrow: up, then (turning) off to the side
		const FLinearColor W(.95f, .97f, 1.f);
		if (bTurn)
		{
			const FVector2D Knee = O + FVector2D(0.f, -48.f), Tip = Knee + FVector2D(Side * 34.f, 0.f);
			Line(O, Knee, 13.f, W);
			Line(Knee + FVector2D(0.f, 0.f), Tip, 13.f, W);
			Tri(Tip + FVector2D(Side * 22.f, 0.f), Tip + FVector2D(0.f, -18.f), Tip + FVector2D(0.f, 18.f), W);
		}
		else if (Goal)
		{
			Line(O, O + FVector2D(0.f, -52.f), 13.f, W);
			Tri(O + FVector2D(0.f, -76.f), O + FVector2D(-18.f, -52.f), O + FVector2D(18.f, -52.f), W);
		}
	}
	const FString What = !Goal ? TEXT("Tur bitti") : Goal->Kind == 'c' ? FString::Printf(TEXT("Müşteri %s"), *Goal->Id) : Goal->Kind == 's' ? TEXT("Şarj durağı") : TEXT("Depo");
	if (F->HandOver() >= 0.f)
	{
		Text(TEXT("Teslim ediliyor"), FVector2D(140.f, 18.f), 3.2f, FLinearColor(.5f, 1.f, .6f));
		Text(FString::Printf(TEXT("kıpırdama  ·  %.0f sn"), FMath::CeilToFloat((1.f - F->HandOver()) * 5.f)), FVector2D(142.f, 78.f), 2.2f, FLinearColor::White);
	}
	else if (Goal)
	{
		Text(bTurn ? Metres(F->TurnM()) : Metres(F->GoalM()), FVector2D(140.f, 14.f), 3.6f, FLinearColor::White);
		Text(bTurn ? (Side > 0 ? TEXT("sonra sağa dön") : TEXT("sonra sola dön")) : (F->GoalM() < 15.f ? TEXT("dur: teslim için 5 sn") : TEXT("düz devam")), FVector2D(142.f, 82.f), 2.f, FLinearColor(.75f, .8f, .9f));
		Text(What, FVector2D(Size.X - 24.f - 360.f, 22.f), 2.2f, FLinearColor(.75f, .85f, 1.f));
		Text(Metres(F->GoalM()), FVector2D(Size.X - 24.f - 360.f, 74.f), 2.f, FLinearColor(.6f, .65f, .75f));
	}
	else
	{
		Text(What, FVector2D(140.f, 30.f), 3.2f, FLinearColor::White);
	}
	// the foot
	Box(0.f, Size.Y - Foot, Size.X, Foot, FLinearColor(.02f, .025f, .04f, 1.f));
	Text(FString::Printf(TEXT("Senin teslimatın: %d   ·   Gün: %d / %d"), F->HandedOver(), F->Served(F->Minute()), F->CustomerCount()), FVector2D(24.f, Size.Y - Foot + 10.f), 1.9f, FLinearColor(.55f, .95f, .6f));
	UKismetRenderingLibrary::EndDrawCanvasToRenderTarget(this, Ctx);
}

void AElectroFlyPawn::DrawCluster(float Soc, bool bCharging)
{
	// the cab's instrument screen (0.30 x 0.10 m, 1200 x 400): the speed large on the left with the gear beside it (the
	// middle is behind the wheel's hub, seen from the seat), the battery on the right with its share and the range it
	// leaves (the plan's kWh a km), labelled; under them charging or empty
	AElectroFleet* F = Fleet();
	if (!ClusterRT || !F)
	{
		return;
	}
	UKismetRenderingLibrary::ClearRenderTarget2D(this, ClusterRT, FLinearColor(.002f, .003f, .006f, 1.f));
	UCanvas* C = nullptr;
	FVector2D Size;
	FDrawToRenderTargetContext Ctx;
	UKismetRenderingLibrary::BeginDrawCanvasToRenderTarget(this, ClusterRT, C, Size, Ctx);
	if (!C)
	{
		return;
	}
	UFont* Font = GEngine->GetLargeFont();
	auto Text = [&](const FString& S, const FVector2D& At, float Scale, const FLinearColor& Col)
	{
		FCanvasTextItem It(At, FText::FromString(S), Font, Col);
		It.Scale = FVector2D(Scale, Scale);
		It.bCentreX = It.bCentreY = true;
		C->DrawItem(It);
	};
	auto Box = [&](float X, float Y, float W, float H, const FLinearColor& Col)
	{
		FCanvasTileItem It(FVector2D(X, Y), FVector2D(W, H), Col);
		It.BlendMode = SE_BLEND_Opaque;
		C->DrawItem(It);
	};
	const float Kmh = FMath::Abs(DriveSpeed) * .036f;
	const TCHAR Gear = DriveSpeed < -5.f || (DriveSpeed <= 5.f && Throttle < 0.f) ? 'R' : (FMath::Abs(DriveSpeed) <= 5.f && Throttle == 0.f ? 'P' : 'D');
	const FLinearColor White(.85f, .9f, .95f), Dim(.25f, .3f, .38f), Green(.1f, .75f, .3f), Red(.9f, .15f, .1f);
	Text(FString::FromInt(FMath::RoundToInt(Kmh)), FVector2D(190.f, 165.f), 7.5f, White);
	Text(TEXT("km/sa"), FVector2D(190.f, 300.f), 2.f, Dim);
	Text(FString::Printf(TEXT("%c"), Gear), FVector2D(390.f, 175.f), 4.f, Gear == 'R' ? FLinearColor(1.f, .5f, .15f) : FLinearColor(.4f, .7f, 1.f));
	const float Share = F->Battery() > 0.f ? FMath::Clamp(Soc / F->Battery(), 0.f, 1.f) : 0.f;
	Box(850.f, 120.f, 280.f, 100.f, White);  // the battery: its case, its tip, the charge in it
	Box(858.f, 128.f, 264.f, 84.f, FLinearColor(.002f, .003f, .006f));
	Box(1130.f, 150.f, 14.f, 40.f, White);
	Box(866.f, 136.f, 248.f * Share, 68.f, Share < .2f ? Red : Green);
	// the range to 100 m (it goes down as it drives: a km a km; a whole number stood still for a minute)
	const float Range = F->ConsumptionKwhKm() > 0.f ? Soc / F->ConsumptionKwhKm() : 0.f;
	Text(FString::Printf(TEXT("%%%d  ·  menzil %s km"), FMath::FloorToInt(Share * 100.f), *FString::Printf(TEXT("%.1f"), Range).Replace(TEXT("."), TEXT(","))), FVector2D(990.f, 270.f), 2.2f, White);
	if (bCharging)
	{
		Text(FString::Printf(TEXT("ŞARJ OLUYOR  ·  %.0f kW"), F->ChargerKw()), FVector2D(600.f, 360.f), 2.2f, Green);
	}
	else if (Share <= 0.f)
	{
		Text(TEXT("BATARYA BİTTİ"), FVector2D(600.f, 360.f), 2.2f, Red);
	}
	UKismetRenderingLibrary::EndDrawCanvasToRenderTarget(this, Ctx);
}

void AElectroFlyPawn::ToggleView()
{
	if (DriveVi >= 0)  // driving: the driver's seat or behind
	{
		Cockpit(!bCockpit);
		Say(3, bCockpit ? TEXT("Şoför koltuğu (C: arkadan)") : TEXT("Arkadan (C: şoför koltuğu)"));
		return;
	}
	bThird = !bThird;
	UpdateView();
	Say(3, bThird ? TEXT("Üçüncü şahıs (C: gözden)") : TEXT("Birinci şahıs (C: arkadan)"));
}

void AElectroFlyPawn::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	PlayerInputComponent->BindKey(EKeys::MouseScrollUp, IE_Pressed, this, &AElectroFlyPawn::Faster);
	PlayerInputComponent->BindKey(EKeys::MouseScrollDown, IE_Pressed, this, &AElectroFlyPawn::Slower);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Pressed, this, &AElectroFlyPawn::BoostOn);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Released, this, &AElectroFlyPawn::BoostOff);
	PlayerInputComponent->BindKey(EKeys::T, IE_Pressed, this, &AElectroFlyPawn::HourOn);
	PlayerInputComponent->BindKey(EKeys::G, IE_Pressed, this, &AElectroFlyPawn::HourBack);
	PlayerInputComponent->BindKey(EKeys::P, IE_Pressed, this, &AElectroFlyPawn::RunTime);
	PlayerInputComponent->BindKey(EKeys::Add, IE_Pressed, this, &AElectroFlyPawn::Faster);
	PlayerInputComponent->BindKey(EKeys::Equals, IE_Pressed, this, &AElectroFlyPawn::Faster);
	PlayerInputComponent->BindKey(EKeys::Subtract, IE_Pressed, this, &AElectroFlyPawn::Slower);
	PlayerInputComponent->BindKey(EKeys::Hyphen, IE_Pressed, this, &AElectroFlyPawn::Slower);
	PlayerInputComponent->BindKey(EKeys::V, IE_Pressed, this, &AElectroFlyPawn::BirdsEye);
	PlayerInputComponent->BindKey(EKeys::M, IE_Pressed, this, &AElectroFlyPawn::ToggleMap);
	PlayerInputComponent->BindKey(EKeys::N, IE_Pressed, this, &AElectroFlyPawn::DayOrNight);
	PlayerInputComponent->BindKey(EKeys::F, IE_Pressed, this, &AElectroFlyPawn::ToggleWalk);
	PlayerInputComponent->BindKey(EKeys::C, IE_Pressed, this, &AElectroFlyPawn::ToggleView);
	PlayerInputComponent->BindKey(EKeys::H, IE_Pressed, this, &AElectroFlyPawn::ToggleHelp);
	PlayerInputComponent->BindKey(EKeys::SpaceBar, IE_Pressed, this, &AElectroFlyPawn::FleetPlay);
	PlayerInputComponent->BindKey(EKeys::Period, IE_Pressed, this, &AElectroFlyPawn::FleetFaster);
	PlayerInputComponent->BindKey(EKeys::Comma, IE_Pressed, this, &AElectroFlyPawn::FleetSlower);
	PlayerInputComponent->BindKey(EKeys::R, IE_Pressed, this, &AElectroFlyPawn::FleetRestart);
	PlayerInputComponent->BindKey(EKeys::Tab, IE_Pressed, this, &AElectroFlyPawn::FollowNext);
	PlayerInputComponent->BindKey(EKeys::K, IE_Pressed, this, &AElectroFlyPawn::ToggleDrive);
	PlayerInputComponent->BindKey(EKeys::Escape, IE_Pressed, this, &AElectroFlyPawn::Escape);
	PlayerInputComponent->BindKey(EKeys::B, IE_Pressed, this, &AElectroFlyPawn::FrontView);
	PlayerInputComponent->BindKey(EKeys::LeftBracket, IE_Pressed, this, &AElectroFlyPawn::LookSlower);
	PlayerInputComponent->BindKey(EKeys::RightBracket, IE_Pressed, this, &AElectroFlyPawn::LookFaster);
	PlayerInputComponent->BindKey(EKeys::LeftMouseButton, IE_Pressed, this, &AElectroFlyPawn::MapPress);
	PlayerInputComponent->BindKey(EKeys::LeftMouseButton, IE_Released, this, &AElectroFlyPawn::MapRelease);
}

AElectroHUD* AElectroFlyPawn::Hud() const
{
	const APlayerController* PC = Cast<APlayerController>(GetController());
	return PC ? Cast<AElectroHUD>(PC->GetHUD()) : nullptr;
}

void AElectroFlyPawn::Faster()  // the wheel: the map's zoom while it is open, else the speed
{
	if (AElectroHUD* H = Hud(); H && H->IsMapOpen())
	{
		H->Zoom(1.f);
		return;
	}
	if (DriveVi >= 0)  // driving: the camera nearer
	{
		DriveDist = FMath::Max(DriveDist / 1.15f, 450.f);
		return;
	}
	Speed = FMath::Min(Speed * 1.5f, 200000.f);
	ShowSpeed();
}

void AElectroFlyPawn::Slower()
{
	if (AElectroHUD* H = Hud(); H && H->IsMapOpen())
	{
		H->Zoom(-1.f);
		return;
	}
	if (DriveVi >= 0)  // driving: the camera farther
	{
		DriveDist = FMath::Min(DriveDist * 1.15f, 1100.f);
		return;
	}
	Speed = FMath::Max(Speed / 1.5f, 500.f);
	ShowSpeed();
}

AElectroFleet* AElectroFlyPawn::Fleet() const
{
	TActorIterator<AElectroFleet> It(GetWorld());
	return It ? *It : nullptr;
}

void AElectroFlyPawn::FleetPlay()
{
	if (AElectroFleet* F = Fleet())
	{
		F->TogglePlay();
		Say(6, F->IsPlaying() ? TEXT("Filo oynuyor") : TEXT("Filo durdu"));
	}
}

void AElectroFlyPawn::FleetFaster()
{
	if (AElectroFleet* F = Fleet())
	{
		F->Faster();
		Say(6, FString::Printf(TEXT("Filo hızı: %g plan dakikası / sn"), F->Rate));
	}
}

void AElectroFlyPawn::FleetSlower()
{
	if (AElectroFleet* F = Fleet())
	{
		F->Slower();
		Say(6, FString::Printf(TEXT("Filo hızı: %g plan dakikası / sn"), F->Rate));
	}
}

void AElectroFlyPawn::FleetRestart()
{
	AElectroFleet* F = Fleet();
	if (!F)
	{
		return;
	}
	// at the wheel: out of it, the day again, and back in the same van in its bay (from the seat if there before)
	const int32 Vi = DriveVi;
	const bool bWasCab = bCockpit;
	if (Vi >= 0)
	{
		ToggleDrive();
	}
	F->Restart();
	F->bClock = true;
	if (Vi >= 0 && F->Vehicles()[Vi].Samples.Num())
	{
		if (UStaticMeshComponent* T = F->TruckOf(Vi))
		{
			const auto& Bay = F->Vehicles()[Vi].Samples[0];
			T->SetWorldLocationAndRotation(Bay.P, FRotator(0.f, Bay.Yaw, 0.f));
		}
		FollowVi = Vi;
		ToggleDrive();
		if (bWasCab && !bCockpit)
		{
			Cockpit(true);
		}
	}
	Say(6, TEXT("Gün baştan: araçlar depoda"));
}

void AElectroFlyPawn::FollowNext()
{
	AElectroFleet* F = Fleet();
	if (!F || F->Vehicles().Num() == 0)
	{
		return;
	}
	if (DriveVi >= 0)
	{
		return;
	}
	FollowVi = FollowVi + 1 < F->Vehicles().Num() ? FollowVi + 1 : -1;
	if (FollowVi >= 0 && bWalk)
	{
		bWalk = false;
		UpdateView();
	}
	Say(6, FollowVi >= 0 ? FString::Printf(TEXT("%s izleniyor (Tab: sıradaki)"), *F->Vehicles()[FollowVi].Id) : FString(TEXT("Serbest kamera")));
}

void AElectroFlyPawn::ToggleHelp()
{
	if (AElectroHUD* H = Hud())
	{
		H->ToggleHelp();
	}
}

void AElectroFlyPawn::ToggleMap()
{
	if (AElectroHUD* H = Hud())
	{
		H->ToggleMap();
	}
}

void AElectroFlyPawn::MapPress()
{
	if (AElectroHUD* H = Hud())
	{
		H->Press();
	}
}

void AElectroFlyPawn::MapRelease()
{
	if (AElectroHUD* H = Hud())
	{
		H->Release();
	}
}

void AElectroFlyPawn::BoostOn()
{
	bBoost = true;
	const float Now = GetWorld()->GetRealTimeSeconds();
	if (Now - LastShift < .35f)
	{
		bRunLock = !bRunLock;
		Say(5, bRunLock ? (bWalk ? TEXT("Koşu kilitli (Shift iki kez: bırak)") : TEXT("Hızlı uçuş kilitli (Shift iki kez: bırak)")) : TEXT("Kilit kalktı"));
		LastShift = -1.f;
		return;
	}
	LastShift = Now;
}

void AElectroFlyPawn::ShowSpeed() const
{
	Say(1, FString::Printf(TEXT("Hız: %.0f m/sn (Shift: x5; yükseldikçe artar)"), Speed / 100.f));
}

void AElectroFlyPawn::BirdsEye()
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC)
	{
		return;
	}
	if (!bAbove)
	{
		Before = GetActorLocation();
		BeforeRot = PC->GetControlRotation();
		SetActorLocation(FVector(Before.X, Before.Y, Before.Z + 80000.f) - BeforeRot.Vector().GetSafeNormal2D() * 50000.f);  // back a little, to see the place
		PC->SetControlRotation(FRotator(-55.f, BeforeRot.Yaw, 0.f));
	}
	else
	{
		SetActorLocation(Before);
		PC->SetControlRotation(BeforeRot);
	}
	bAbove = !bAbove;
	Say(2, bAbove ? TEXT("Kuşbakışı (V: geri dön)") : TEXT("Yere dönüldü"));
}

void AElectroFlyPawn::StepTime(float Hours)
{
	if (AElectroFleet* F = Fleet())
	{
		F->bClock = false;  // the hour by hand: the sun no longer follows the plan (R gives it back)
	}
	for (TActorIterator<AElectroDayNight> It(GetWorld()); It; ++It)
	{
		It->Step(Hours);
	}
}

void AElectroFlyPawn::RunTime()
{
	if (AElectroFleet* F = Fleet())
	{
		F->bClock = false;
	}
	for (TActorIterator<AElectroDayNight> It(GetWorld()); It; ++It)
	{
		It->ToggleRun();
		Say(3, It->IsRunning() ? TEXT("Zaman akıyor: bir gün 4 dakikada (P: durdur)") : TEXT("Zaman durdu"));
	}
}

void AElectroFlyPawn::DayOrNight()
{
	if (AElectroFleet* F = Fleet())
	{
		F->bClock = false;
	}
	for (TActorIterator<AElectroDayNight> It(GetWorld()); It; ++It)
	{
		const bool bNight = It->Hour < 7.f || It->Hour > 18.5f;
		It->Step((bNight ? 10.5f : 21.f) - It->Hour);
		Say(3, bNight ? TEXT("Gündüz (N: gece)") : TEXT("Gece (N: gündüz)"));
	}
}

void AElectroFlyPawn::Say(int32 Key, const FString& Text) const
{
	if (AElectroHUD* H = Hud())  // on the HUD: the engine's debug messages are gone in a shipped game
	{
		H->Toast(Text);
	}
}

void AElectroFlyPawn::LookSlower()
{
	Look = FMath::Max(Look / 1.25f, .05f);
	Say(4, FString::Printf(TEXT("Fare hassasiyeti: %.2f ([ ve ])"), Look));
}

void AElectroFlyPawn::LookFaster()
{
	Look = FMath::Min(Look * 1.25f, 2.f);
	Say(4, FString::Printf(TEXT("Fare hassasiyeti: %.2f ([ ve ])"), Look));
}

bool AElectroFlyPawn::Ground(const FVector& At, float& Z) const
{
	// the street, sidewalk or floor under a place: the first surface down from 3 m over it (the city's meshes, traced
	// against their own triangles)
	FHitResult Hit;
	FCollisionQueryParams Q(TEXT("ElectroGround"), true, this);
	if (GetWorld()->LineTraceSingleByChannel(Hit, At + FVector(0, 0, 300.f), At - FVector(0, 0, 100000.f), ECC_Visibility, Q) && Hit.ImpactPoint.Z > 150.f)
	{
		Z = Hit.ImpactPoint.Z;
		return true;
	}
	return false;  // nothing, or the sea's plane (no street is under 1.5 m)
}

bool AElectroFlyPawn::StreetNear(const FVector2D& At, FVector& Out, float* OutYaw) const
{
	// the nearest sidewalk or lane (the city builder's walks and lanes, a point every 10 m) within 500 m, its surface
	// traced from 3 m above (a roof or a courtyard never)
	static TArray<FVector> Streets;
	static TArray<float> Yaws;  // each point's way along its path
	if (Streets.Num() == 0)
	{
		for (const TCHAR* Key : {TEXT("walks"), TEXT("lanes")})
		{
			TArray<FElectroPath> Paths;
			ElectroLoadPaths(Key, Paths);
			for (const FElectroPath& Path : Paths)
			{
				for (float D = 0.f; D < Path.Length(); D += 1000.f)
				{
					FVector P, Dir;
					Path.At(D, P, Dir);
					Streets.Add(P);
					Yaws.Add(Dir.Rotation().Yaw);
				}
			}
		}
	}
	int32 BestI = INDEX_NONE;
	float BestD = 50000.f * 50000.f;
	FVector Best = FVector::ZeroVector;
	for (int32 i = 0; i < Streets.Num(); ++i)
	{
		const float D = FVector2D::DistSquared(FVector2D(Streets[i].X, Streets[i].Y), At);
		if (D < BestD)
		{
			BestD = D;
			Best = Streets[i];
			BestI = i;
		}
	}
	float Z;
	if (Best.IsZero() || !Ground(Best, Z))
	{
		return false;
	}
	Out = FVector(Best.X, Best.Y, Z + 165.f);  // the eyes over the street
	if (OutYaw)
	{
		const float Y = Yaws[BestI];
		*OutYaw = FMath::Abs(FMath::FindDeltaAngleDegrees(Y, -90.f)) <= 90.f ? Y : Y + 180.f;
	}
	return true;
}

void AElectroFlyPawn::ArriveAt(const FVector& Target, float Height, bool bOnFoot, float Yaw)
{
	if (DriveVi >= 0)  // out of the van first
	{
		ToggleDrive();
	}
	FollowVi = -1;
	bAbove = false;
	SetActorLocation(Target);
	if (UPawnMovementComponent* M = GetMovementComponent())
	{
		M->StopMovementImmediately();
	}
	LastGood = Target;
	bWalk = bOnFoot;
	FaceYaw = ArriveYaw = Yaw;
	UpdateView();
	ArriveTo = Arm->TargetArmLength;
	ArriveFrom = FMath::Max(Height, ArriveTo + 100.f);
	Arm->TargetArmLength = ArriveFrom;
	Arm->bDoCollisionTest = false;  // (a balcony or a tree between would cut the long arm short)
	ArriveT0 = GetWorld()->GetRealTimeSeconds();
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		PC->SetControlRotation(FRotator(-89.f, -90.f, 0.f));  // straight down, north up: the map's view
		PC->SetIgnoreMoveInput(true);
		PC->SetIgnoreLookInput(true);
	}
}

void AElectroFlyPawn::ToggleWalk()
{
	if (!bWalk)
	{
		FVector Best;
		if (!StreetNear(FVector2D(GetActorLocation().X, GetActorLocation().Y), Best))
		{
			Say(3, TEXT("Burada sokak yok: yürüme ayrıntılı şehirde (haritada açık renkli yerler)"));
			return;
		}
		SetActorLocation(Best);
		LastGood = Best;
		bWalk = true;
		bAbove = false;
		FaceYaw = Controller ? Controller->GetControlRotation().Yaw : 0.f;
		Say(3, TEXT("Yürüme: W A S D, Shift koş, C kamera (F: uçuşa dön)"));
	}
	else
	{
		bWalk = false;
		Say(3, TEXT("Uçuş (F: yürü)"));
	}
	UpdateView();
}

void AElectroFlyPawn::MoveForward(float Val)
{
	if (DriveVi >= 0)
	{
		Throttle = Val;
		return;
	}
	if (!bWalk)
	{
		Super::MoveForward(Val);
		return;
	}
	if (Val != 0.f && Controller)  // on the ground: along the heading, not into the ground where the eyes look
	{
		AddMovementInput(FRotator(0.f, Controller->GetControlRotation().Yaw, 0.f).Vector(), Val);
	}
}

void AElectroFlyPawn::MoveRight(float Val)
{
	if (DriveVi >= 0)
	{
		Steer = Val;
		return;
	}
	if (!bWalk)
	{
		Super::MoveRight(Val);
		return;
	}
	if (Val != 0.f && Controller)
	{
		AddMovementInput(FRotationMatrix(FRotator(0.f, Controller->GetControlRotation().Yaw, 0.f)).GetScaledAxis(EAxis::Y), Val);
	}
}

void AElectroFlyPawn::MoveUp_World(float Val)
{
	if (!bWalk && DriveVi < 0)
	{
		Super::MoveUp_World(Val);
	}
}

void AElectroFlyPawn::ToggleDrive()
{
	AElectroFleet* F = Fleet();
	if (!F)
	{
		return;
	}
	if (DriveVi >= 0)  // out: on foot beside it, on the nearest pavement; the vehicle back on its timetable
	{
		const FVector Left = FRotator(0.f, DriveYaw - 90.f, 0.f).Vector();
		SetActorLocation(DrivePos + Left * 250.f + FVector(0, 0, 165.f));
		Cockpit(false);
		F->Drive(-1);
		DriveVi = -1;
		DriveSpeed = 0.f;
		if (AElectroHUD* H = Hud())
		{
			H->Kmh = -1.f;
		}
		bWalk = false;
		ToggleWalk();
		return;
	}
	// in: the vehicle followed (Tab), else the nearest one in sight within 30 m
	int32 Vi = FollowVi;
	if (Vi < 0)
	{
		float Best = 3000.f;
		for (int32 i = 0; i < F->Vehicles().Num(); ++i)
		{
			const UStaticMeshComponent* T = F->TruckOf(i);
			const float D = T && T->IsVisible() ? FVector::Dist(T->GetComponentLocation(), GetActorLocation()) : 1e9f;
			if (D < Best)
			{
				Best = D;
				Vi = i;
			}
		}
	}
	UStaticMeshComponent* T = F->TruckOf(Vi);
	if (!T)
	{
		Say(6, TEXT("Yakında kamyon yok: Tab ile birini izle, sonra K"));
		return;
	}
	DriveVi = Vi;
	DrivePos = T->GetComponentLocation();
	DriveYaw = T->GetComponentRotation().Yaw;
	DriveSpeed = Wheel = 0.f;
	T->SetVisibility(true);
	F->Drive(Vi);
	FollowVi = -1;
	bWalk = false;
	UpdateView();
	if (FParse::Param(FCommandLine::Get(), TEXT("Cockpit")))  // (the unattended shots: from the driver's seat)
	{
		Cockpit(true);
	}
	Say(6, FString::Printf(TEXT("%s sende: W ya da yukarı ok gaz, S ya da aşağı ok fren ve geri, A D ya da sol sağ ok direksiyon, C şoför koltuğu (K: in)"), *F->Vehicles()[Vi].Id));
}

void AElectroFlyPawn::FrontView()
{
	if (!bWalk || !Controller)
	{
		return;
	}
	// the camera turned round the body to face it (the body keeps its heading while it stands), a little from above
	const float Front = FaceYaw + 180.f;
	const bool bBack = FMath::Abs(FMath::FindDeltaAngleDegrees(Controller->GetControlRotation().Yaw, Front)) < 45.f;
	Controller->SetControlRotation(FRotator(-8.f, bBack ? FaceYaw : Front, 0.f));
	Say(3, bBack ? TEXT("Arkadan (B: önden)") : TEXT("Önden (B: arkadan)"));
}

void AElectroFlyPawn::Escape()
{
	if (AElectroHUD* H = Hud(); H && H->IsMapOpen())  // the map open: closes it
	{
		H->ToggleMap();
		return;
	}
	const float Now = GetWorld()->GetTimeSeconds();
	if (Now - EscAt < 2.f)
	{
		UKismetSystemLibrary::QuitGame(this, Cast<APlayerController>(GetController()), EQuitPreference::Quit, false);
		return;
	}
	EscAt = Now;
	Say(7, TEXT("Çıkmak için Esc'ye tekrar bas"));
}

void AElectroFlyPawn::DriveTick(float Dt)
{
	AElectroFleet* F = Fleet();
	UStaticMeshComponent* T = F ? F->TruckOf(DriveVi) : nullptr;
	if (!T)
	{
		DriveVi = -1;
		return;
	}
	static const bool bAuto = FString(FCommandLine::Get()).Contains(TEXT("-AutoDrive="));  // (the unattended shots: full throttle)
	if (bAuto)
	{
		Throttle = 1.f;
	}
	// -AutoFollow (the unattended tests): along the guide's arrows at 20 km/h, steering for the first one; within 12 m
	// of the next stop it stops there (the hand-over)
	static const bool bFollow = FParse::Param(FCommandLine::Get(), TEXT("AutoFollow"));
	FVector Aim;
	if (bFollow)
	{
		const AElectroFleet::FNode* Goal = F->DriverGoal();
		if (Goal && FVector::Dist2D(DrivePos, Goal->Kerb.Z != 0.f ? Goal->Kerb : Goal->Pos) < 1200.f)
		{
			Throttle = DriveSpeed > 1.f ? -1.f : 0.f;
			Steer = 0.f;
		}
		else if (F->GuidePoint(0, Aim) || F->GuidePoint(1, Aim))
		{
			const float Turn = FMath::FindDeltaAngleDegrees(DriveYaw, FMath::RadiansToDegrees(FMath::Atan2(Aim.Y - DrivePos.Y, Aim.X - DrivePos.X)));
			Steer = FMath::Clamp(Turn / 20.f, -1.f, 1.f);
			Throttle = DriveSpeed < 550.f ? 1.f : 0.f;
		}
	}
	if (const APlayerController* PC = Cast<APlayerController>(GetController()))  // the arrow keys as well as W A S D
	{
		// the keys as pedals: forward alone pulls, back alone brakes (then backs); both at once, the one against the way
		// it goes brakes (rolling on, back held with forward still down: it slows to a stop). No key: the axis (a pad)
		const bool bOn = PC->IsInputKeyDown(EKeys::Up) || PC->IsInputKeyDown(EKeys::W);
		const bool bBack = PC->IsInputKeyDown(EKeys::Down) || PC->IsInputKeyDown(EKeys::S);
		if (bOn && bBack)
		{
			Throttle = DriveSpeed > 1.f ? -1.f : (DriveSpeed < -1.f ? 1.f : 0.f);
		}
		else if (bOn || bBack)
		{
			Throttle = bOn ? 1.f : -1.f;
		}
		Steer = FMath::Clamp(Steer + (PC->IsInputKeyDown(EKeys::Right) ? 1.f : 0.f) - (PC->IsInputKeyDown(EKeys::Left) ? 1.f : 0.f), -1.f, 1.f);
	}
	// an electric van: up to 100 km/h (0-50 in about 5 s, the pull fading towards the top as an electric motor's
	// does), brakes at 9 m/s², backs at up to 12 km/h, rolls to a stop with nothing pressed
	const float Max = 2780.f;
	float Acc;
	const bool bFlat = F->SocOf(DriveVi, F->Minute()) <= 0.f;  // the battery empty: no pull, it only rolls and brakes
	if (bFlat && !bFlatSaid)
	{
		Say(6, TEXT("Batarya bitti: araç çekmiyor. Bir şarj istasyonuna götür (yeşil şimşek)"));
	}
	bFlatSaid = bFlat;
	if (Throttle > 0.f)
	{
		Acc = DriveSpeed < -1.f ? 900.f : (bFlat ? 0.f : 270.f * Throttle * FMath::Clamp(1.4f - DriveSpeed / Max, .25f, 1.f));
	}
	else if (Throttle < 0.f)
	{
		Acc = DriveSpeed > 1.f ? -900.f : 160.f * Throttle;
	}
	else
	{
		Acc = -FMath::Sign(DriveSpeed) * FMath::Min(150.f, FMath::Abs(DriveSpeed) / FMath::Max(Dt, 1e-3f));
	}
	const float Was = DriveSpeed;
	DriveSpeed = FMath::Clamp(DriveSpeed + Acc * Dt, -330.f, Max);
	// the wheels turn up to 32° at a crawl, 9° at 50 km/h, 6° from 58 km/h, and back when let go; a 3 m wheelbase
	Wheel = FMath::FInterpTo(Wheel, Steer * FMath::Lerp(32.f, 6.f, FMath::Clamp(FMath::Abs(DriveSpeed) / 1600.f, 0.f, 1.f)), Dt, 5.f);
	DriveYaw += FMath::RadiansToDegrees(DriveSpeed / 300.f * FMath::Tan(FMath::DegreesToRadians(Wheel))) * Dt;
	const FVector Fwd = FRotator(0.f, DriveYaw, 0.f).Vector();
	const FVector Rt(-Fwd.Y, Fwd.X, 0.f);
	FCollisionQueryParams Q(TEXT("ElectroDrive"), true, this);
	Q.AddIgnoredActor(F);
	FHitResult Hit;
	FVector Next = DrivePos + Fwd * DriveSpeed * Dt;
	// a wall, a post or a car at bumper height ahead (or behind, backing): it stops
	const float Dir = DriveSpeed >= 0.f ? 1.f : -1.f;
	for (const float Side : {-90.f, 0.f, 90.f})
	{
		const FVector From = DrivePos + Fwd * (Dir * 240.f) + Rt * Side + FVector(0, 0, 70.f);
		if (FMath::Abs(DriveSpeed) > 1.f && GetWorld()->LineTraceSingleByChannel(Hit, From, From + Fwd * (DriveSpeed * Dt + Dir * 30.f), ECC_Visibility, Q))
		{
			DriveSpeed = 0.f;
			Next = DrivePos;
			break;
		}
	}
	// someone in the way (2.4 m wide, the step and a metre and a half ahead): it stops (they step aside: AElectroCrowd);
	// a car of the traffic or another van of the fleet in the way: it stops too
	AElectroCrowd* Crowd = The<AElectroCrowd>(GetWorld());
	AElectroTraffic* Traffic = The<AElectroTraffic>(GetWorld());
	const FVector Nose = DrivePos + Fwd * (Dir * 250.f);
	if (Crowd)
	{
		// whoever is in its way, from 1.5 m behind its rear to where it is in 2.5 seconds (at least 6 m past the nose),
		// 1.5 m each side of its line: they get out of it; standing too (nobody walks into a van that waits)
		Crowd->Clear(DrivePos - Fwd * (Dir * 400.f), Fwd * Dir, 650.f + FMath::Max(600.f, FMath::Abs(DriveSpeed) * 2.5f), 150.f);
	}
	bool bInWay = Crowd && Crowd->Blocking(Nose, Fwd * Dir, FMath::Abs(DriveSpeed) * Dt + 150.f, 120.f);
	bInWay = bInWay || (Traffic && Traffic->Blocking(Nose, Fwd * Dir, FMath::Abs(DriveSpeed) * Dt + 80.f, 110.f));
	for (int32 v = 0; v < F->Vehicles().Num() && !bInWay; ++v)
	{
		if (const UStaticMeshComponent* O = v != DriveVi ? F->TruckOf(v) : nullptr; O && O->IsVisible())
		{
			const FVector G = O->GetComponentLocation() - DrivePos;
			const float Along = FVector::DotProduct(G, Fwd * Dir);
			bInWay = Along > 0.f && Along < 660.f + FMath::Abs(DriveSpeed) * Dt && FMath::Abs(FVector::DotProduct(G, Rt)) < 230.f && FMath::Abs(G.Z) < 300.f;
		}
	}
	if (FMath::Abs(DriveSpeed) > 1.f && bInWay)
	{
		DriveSpeed = 0.f;
		Next = DrivePos;
	}
	// a wall or a parked car at a side (its rear, middle and front, a metre up, traced out to 1.25 m): pushed off it,
	// sliding along instead of into the building
	for (const float Along : {-220.f, 0.f, 220.f})
	{
		for (const float Side : {-1.f, 1.f})
		{
			const FVector O = Next + Fwd * Along + FVector(0, 0, 100.f);
			if (GetWorld()->LineTraceSingleByChannel(Hit, O, O + Rt * (Side * 125.f), ECC_Visibility, Q))
			{
				Next -= Rt * (Side * (125.f - Hit.Distance));
			}
		}
	}
	// the axles on the city's ground (from 1.5 m over them to 3 m under): it leans on a slope; no ground there (the sea,
	// the edge of the city) and it stays
	float Zf = 0.f, Zr = 0.f;
	const FVector Front = Next + Fwd * 150.f, Rear = Next - Fwd * 150.f;
	const bool bF = GetWorld()->LineTraceSingleByChannel(Hit, Front + FVector(0, 0, 150.f), Front - FVector(0, 0, 300.f), ECC_Visibility, Q) && Hit.ImpactPoint.Z > 150.f;
	Zf = Hit.ImpactPoint.Z;
	const bool bR = GetWorld()->LineTraceSingleByChannel(Hit, Rear + FVector(0, 0, 150.f), Rear - FVector(0, 0, 300.f), ECC_Visibility, Q) && Hit.ImpactPoint.Z > 150.f;
	Zr = Hit.ImpactPoint.Z;
	float Pitch = T->GetComponentRotation().Pitch;
	if (bF && bR)
	{
		DrivePos = FVector(Next.X, Next.Y, FMath::FInterpTo(DrivePos.Z, (Zf + Zr) / 2.f, Dt, 15.f));
		Pitch = FMath::FInterpTo(Pitch, FMath::RadiansToDegrees(FMath::Atan2(Zf - Zr, 300.f)), Dt, 10.f);
	}
	else
	{
		DriveSpeed = 0.f;
	}
	// on its springs: the nose up a little accelerating, down braking; leaning out of a turn
	Lean = FMath::FInterpTo(Lean, FMath::Clamp((DriveSpeed - Was) / Dt / 900.f * 2.f, -2.5f, 1.5f), Dt, 4.f);
	Sway = FMath::FInterpTo(Sway, FMath::Clamp(-Wheel * DriveSpeed / 1390.f * .25f, -3.f, 3.f), Dt, 4.f);
	// the battery: what this step drove off it (the plan's kWh a km), or what a charger put in while it stands by one
	const float Moved = FVector::Dist2D(T->GetComponentLocation(), DrivePos);
	F->DriveEnergy(Dt, Moved < 2000.f ? Moved : 0.f, FMath::Abs(DriveSpeed) < 5.f && Throttle == 0.f);  // (charging parked only, not rolling by)
	T->SetWorldLocationAndRotation(DrivePos, FRotator(Pitch + Lean, DriveYaw, Sway));
	F->SetSteer(Wheel);
	// the camera as in a driving game: round a point over the van's roof a little ahead of its middle, DriveDist away,
	// 10 degrees down by default (over the roof: the road ahead in sight); the mouse turns it round the van, and 1.5 s
	// after it was last moved it swings back behind; a wall between pulls it in
	const FVector Pivot = DrivePos + Fwd * 100.f + FVector(0, 0, 240.f);
	if (Controller)
	{
		FRotator R = Controller->GetControlRotation();
		if (GetWorld()->GetTimeSeconds() - LookedAt > 1.5f)
		{
			R = FMath::RInterpTo(R, FRotator(bCockpit ? -12.f : -10.f, DriveYaw, 0.f), Dt, 2.5f);
		}
		R.Pitch = FMath::ClampAngle(R.Pitch, -40.f, bCockpit ? 30.f : 8.f);
		R.Roll = 0.f;
		Controller->SetControlRotation(R);
		if (bCockpit)  // the driver's eyes over the left seat
		{
			SetActorLocation(T->GetComponentTransform().TransformPosition(F->DriverEye));
			if (GetWorld()->GetTimeSeconds() > ClusterAt)  // the instrument screen, five times a second
			{
				ClusterAt = GetWorld()->GetTimeSeconds() + .2f;
				DrawCluster(F->SocOf(DriveVi, F->Minute()), F->ChargingNow(DriveVi, F->Minute()));
				DrawNav();
			}
			if (SteeringWheel)  // the wheel turned twelve times the road wheels' angle, tilted towards the driver
			{
				SteeringWheel->SetRelativeRotation(FQuat(FRotator(60.f, 0.f, 0.f)) * FQuat(FVector::UpVector, FMath::DegreesToRadians(Wheel * 12.f)));
			}
		}
		else
		{
			FVector At = Pivot - R.Vector() * DriveDist;
			if (GetWorld()->LineTraceSingleByChannel(Hit, Pivot, At, ECC_Visibility, Q))
			{
				At = Hit.ImpactPoint + Hit.ImpactNormal * 40.f;
			}
			SetActorLocation(At);
		}
	}
	if (AElectroHUD* H = Hud())
	{
		H->Kmh = FMath::Abs(DriveSpeed) * .036f;
		H->Gear = DriveSpeed < -5.f || (DriveSpeed <= 5.f && Throttle < 0.f) ? 'R' : (FMath::Abs(DriveSpeed) <= 5.f && Throttle == 0.f ? 'P' : 'D');
		H->Charge = F->Battery() > 0.f ? F->SocOf(DriveVi, F->Minute()) / F->Battery() : -1.f;
		H->RangeKm = F->ConsumptionKwhKm() > 0.f ? F->SocOf(DriveVi, F->Minute()) / F->ConsumptionKwhKm() : 0.f;
		H->bCharging = F->ChargingNow(DriveVi, F->Minute());
	}
}

void AElectroFlyPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// -AutoDrive=N: at the wheel of vehicle N from the start (the unattended shots)
	static int32 AutoDrive = [] { int32 N = 0; FParse::Value(FCommandLine::Get(), TEXT("-AutoDrive="), N); return N; }();
	if (AutoDrive > 0 && GetWorld()->GetTimeSeconds() > 4.f)
	{
		FollowVi = AutoDrive - 1;
		AutoDrive = 0;
		ToggleDrive();
	}
	if (DriveVi >= 0)
	{
		DriveTick(FMath::Min(DeltaSeconds, .1f));
		return;
	}
	if (ArriveT0 >= 0.f && Controller)  // coming down from the map: the camera's distance on a log scale, the tilt late
	{
		const float T = FMath::Clamp((GetWorld()->GetRealTimeSeconds() - ArriveT0) / 3.2f, 0.f, 1.f);
		const float E = FMath::InterpEaseInOut(0.f, 1.f, T, 2.2f);
		Arm->TargetArmLength = FMath::Exp(FMath::Lerp(FMath::Loge(ArriveFrom), FMath::Loge(FMath::Max(ArriveTo, 60.f)), E));
		const float Tilt = FMath::SmoothStep(.45f, 1.f, T);
		Controller->SetControlRotation(FRotator(FMath::Lerp(-89.f, bWalk ? -12.f : -30.f, Tilt), -90.f + FMath::FindDeltaAngleDegrees(-90.f, ArriveYaw) * Tilt, 0.f));
		if (T >= 1.f)
		{
			ArriveT0 = -1.f;
			Arm->bDoCollisionTest = true;
			UpdateView();
			if (APlayerController* PC = Cast<APlayerController>(Controller))
			{
				PC->SetIgnoreMoveInput(false);
				PC->SetIgnoreLookInput(false);
			}
			Say(3, bWalk ? TEXT("Vardın: W A S D yürü, Shift koş  ·  M: harita") : TEXT("Ayrıntılı şehrin dışı: havadan (M: harita)"));
		}
	}
	// -LookTruck=N: the camera 9 m off vehicle N's front right, 2 m up, looking at it (the unattended shots; -LookYaw=
	// degrees round from its nose, -LookDist= cm)
	static int32 LookTruck = [] { int32 N = 0; FParse::Value(FCommandLine::Get(), TEXT("-LookTruck="), N); return N; }();
	static float LookYaw = [] { float A = 50.f; FParse::Value(FCommandLine::Get(), TEXT("-LookYaw="), A); return A; }();
	static float LookDist = [] { float D = 900.f; FParse::Value(FCommandLine::Get(), TEXT("-LookDist="), D); return D; }();
	if (LookTruck > 0)
	{
		if (const UStaticMeshComponent* T = Fleet() ? Fleet()->TruckOf(LookTruck - 1) : nullptr)
		{
			const FVector At = T->GetComponentLocation() + FVector(0, 0, 120.f);
			SetActorLocation(At + FRotator(0.f, T->GetComponentRotation().Yaw + LookYaw, 0.f).Vector() * LookDist + FVector(0, 0, 80.f));
			if (Controller)
			{
				Controller->SetControlRotation((At - GetActorLocation()).Rotation());
			}
		}
		return;
	}
	if (UFloatingPawnMovement* Move = Cast<UFloatingPawnMovement>(GetMovementComponent()))
	{
		const float Height = FMath::Clamp(GetActorLocation().Z / 10000.f, 1.f, 30.f);  // x1 under 100 m, x10 at 1 km
		const bool bFast = bBoost || bRunLock;
		const float V = bWalk ? (bFast ? 500.f : 140.f) : Speed * (bFast ? 5.f : 1.f) * Height;
		Move->MaxSpeed = V;
		Move->Acceleration = V * 4.f;  // up to speed in a quarter second, stops as quickly
		Move->Deceleration = V * 8.f;
	}
	// -Follow=N: the camera behind vehicle N from the start (as Tab N times)
	static int32 FollowFirst = [] { int32 N = 0; FParse::Value(FCommandLine::Get(), TEXT("-Follow="), N); return N; }();
	if (FollowFirst > 0 && GetWorld()->GetTimeSeconds() > 2.f)
	{
		FollowVi = FollowFirst - 2;
		FollowFirst = 0;
		FollowNext();
	}
	// -AutoWalk: on foot, ahead along the heading by itself (the walk in the unattended shots)
	static const bool bAutoWalk = FParse::Param(FCommandLine::Get(), TEXT("AutoWalk"));
	if (bAutoWalk && bWalk)
	{
		MoveForward(1.f);
	}
	// on foot from the start (İstiklal at Taksim, the level's PlayerStart); the unattended shots fly unless -StartWalk
	static bool bStartWalk = FParse::Param(FCommandLine::Get(), TEXT("StartWalk")) || !FString(FCommandLine::Get()).Contains(TEXT("-AutoShotCam="));
	if (bStartWalk && GetWorld()->GetTimeSeconds() > 1.f)
	{
		bStartWalk = false;
		if (GetActorLocation().Z < 150.f)  // never in the sea: back to the start
		{
			if (TActorIterator<APlayerStart> It(GetWorld()); It)
			{
				SetActorLocation(It->GetActorLocation());
				if (Controller)
				{
					Controller->SetControlRotation(It->GetActorRotation());
				}
			}
		}
		ToggleWalk();
		if (FParse::Param(FCommandLine::Get(), TEXT("FaceCam")))  // (the unattended shots: from the front)
		{
			FrontView();
		}
		float StartYaw = 0.f;  // -StartYaw=degrees added to the heading (the unattended shots)
		if (FParse::Value(FCommandLine::Get(), TEXT("-StartYaw="), StartYaw) && Controller)
		{
			Controller->SetControlRotation(Controller->GetControlRotation() + FRotator(0.f, StartYaw, 0.f));
		}
		UE_LOG(LogTemp, Display, TEXT("StartWalk: %s at %s"), bWalk ? TEXT("walking") : TEXT("no ground"), *GetActorLocation().ToString());
		FHitResult Hit;  // what the ground trace finds, for checking
		FCollisionQueryParams Q(TEXT("ElectroGround"), true, this);
		for (float Up : {300.f, 5000.f, 50000.f})
		{
			if (GetWorld()->LineTraceSingleByChannel(Hit, GetActorLocation() + FVector(0, 0, Up), GetActorLocation() - FVector(0, 0, 100000.f), ECC_Visibility, Q))
			{
				UE_LOG(LogTemp, Display, TEXT("StartWalk trace from +%.0f: %s at z %.0f"), Up, Hit.GetActor() ? *Hit.GetActor()->GetActorLabel() : TEXT("?"), Hit.ImpactPoint.Z);
			}
		}
	}
	if (bWalk && bThird && Body->GetSkeletalMeshAsset())  // hidden while a wall brings the camera into the head
	{
		Show(FVector::Dist(Cam->GetComponentLocation(), GetActorLocation()) > 90.f);
	}
	if (FollowVi >= 0)  // following a vehicle: 14 m behind it, 7 m up, looking at it; moving the camera lets it go
	{
		AElectroFleet* F = Fleet();
		if (!F || !F->Vehicles().IsValidIndex(FollowVi) || GetLastMovementInputVector().SizeSquared() > 0.f)
		{
			FollowVi = -1;
		}
		else
		{
			const AElectroFleet::FVehicle& V = F->Vehicles()[FollowVi];
			const FVector Back = FRotator(0.f, V.Yaw, 0.f).Vector();
			const FVector Want = V.Pos - Back * 1400.f + FVector(0, 0, 700.f);
			SetActorLocation(FMath::VInterpTo(GetActorLocation(), Want, DeltaSeconds, 3.f));
			if (Controller)
			{
				const FRotator Aim = (V.Pos + FVector(0, 0, 150.f) - GetActorLocation()).Rotation();
				Controller->SetControlRotation(FMath::RInterpTo(Controller->GetControlRotation(), Aim, DeltaSeconds, 4.f));
			}
		}
	}
	if (bShown)  // the body turns to where it goes and walks, runs or stands
	{
		const FVector V = GetVelocity();
		const float Sp = V.Size2D();
		if (Sp > 20.f)
		{
			FaceYaw = FMath::FixedTurn(FaceYaw, V.Rotation().Yaw, 540.f * DeltaSeconds);
		}
		Body->SetWorldRotation(FRotator(0.f, FaceYaw - 90.f, 0.f));  // the model faces +y
		const int32 G = Sp < 20.f ? 0 : (Sp < 300.f ? 1 : 2);
		if (G != Gait && Anims[G])
		{
			Skin->PlayAnimation(Anims[G], true);
			Gait = G;
		}
	}
	if (bWalk)  // nobody walked through: out of the people, the cars and the vans (35 cm round the body)
	{
		const FVector Feet = GetActorLocation() - FVector(0, 0, 165.f);
		FVector Push = FVector::ZeroVector;
		if (const AElectroCrowd* Crowd = The<AElectroCrowd>(GetWorld()))
		{
			Push += Crowd->PushOut(Feet, 35.f);
		}
		if (const AElectroTraffic* Traffic = The<AElectroTraffic>(GetWorld()))
		{
			Push += Traffic->PushOut(Feet, 35.f);
		}
		if (const AElectroFleet* F = Fleet())
		{
			for (int32 v = 0; v < F->Vehicles().Num(); ++v)
			{
				if (const UStaticMeshComponent* T = F->TruckOf(v); T && T->IsVisible())
				{
					const FVector Fw = FRotator(0.f, T->GetComponentRotation().Yaw, 0.f).Vector(), Rs(-Fw.Y, Fw.X, 0.f);
					const FVector G = Feet - T->GetComponentLocation();
					const float A = FVector::DotProduct(G, Fw), B = FVector::DotProduct(G, Rs);
					const float Ia = 355.f - FMath::Abs(A), Ib = 147.f - FMath::Abs(B);
					if (Ia > 0.f && Ib > 0.f && FMath::Abs(G.Z) < 300.f)
					{
						Push += Ia < Ib ? Fw * FMath::Sign(A) * Ia : Rs * FMath::Sign(B) * Ib;
					}
				}
			}
		}
		Push.Z = 0.f;
		if (!Push.IsNearlyZero())
		{
			SetActorLocation(GetActorLocation() + Push.GetClampedToMaxSize(60.f));
		}
	}
	if (bWalk)  // the eyes 1.65 m over the ground, following steps and slopes
	{
		// the ground near the feet only: from 60 cm over them to 3 m under (not a balcony or an awning over the head,
		// not the sea's plane under the city); none there (a gap, the edge of the streets) and the step is undone. Under
		// the middle and 20 cm round it, the highest: at a kerb's edge both feet on top of it, neither in it
		FVector L = GetActorLocation();
		const float Feet = L.Z - 165.f;
		FHitResult Hit;
		FCollisionQueryParams Q(TEXT("ElectroWalk"), true, this);
		float Top = -1.e9f;
		for (const FVector2D O : {FVector2D(0.f, 0.f), FVector2D(20.f, 0.f), FVector2D(-20.f, 0.f), FVector2D(0.f, 20.f), FVector2D(0.f, -20.f)})
		{
			if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(L.X + O.X, L.Y + O.Y, Feet + 60.f), FVector(L.X + O.X, L.Y + O.Y, Feet - 300.f), ECC_Visibility, Q) && Hit.ImpactPoint.Z > 150.f)
			{
				Top = FMath::Max(Top, Hit.ImpactPoint.Z);
			}
		}
		if (Top > 150.f)
		{
			L.Z = FMath::FInterpTo(L.Z, Top + 165.f, DeltaSeconds, 12.f);
			SetActorLocation(L);
			LastGood = L;
		}
		else if (!LastGood.IsZero())
		{
			SetActorLocation(LastGood);
		}
	}
}

AActor* AElectroGameMode::ChoosePlayerStart_Implementation(AController* Player)
{
	if (TActorIterator<APlayerStart> It(GetWorld()); It)
	{
		return *It;  // the one start, whatever the rating (the spawn adjusts the pawn out of what it touches)
	}
	return Super::ChoosePlayerStart_Implementation(Player);
}

AElectroGameMode::AElectroGameMode()
{
	DefaultPawnClass = AElectroFlyPawn::StaticClass();
	HUDClass = AElectroHUD::StaticClass();
}
