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
#include "Engine/Font.h"
#include "Rendering/SlateRenderer.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Styling/CoreStyle.h"
#include "ElectroInstances.h"
#include "Engine/OverlapResult.h"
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
#include "Components/AudioComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Engine/GameViewportClient.h"
#include "Sound/SoundBase.h"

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
	// U66: no motion blur from the seat: the turning steering wheel was smeared into a grey disc ("dönünce de kalite
	// gidiyor"); behind the van the blur stays
	if (Cam)
	{
		Cam->PostProcessSettings.bOverride_MotionBlurAmount = bOn;
		Cam->PostProcessSettings.MotionBlurAmount = 0.f;
		Cam->PostProcessBlendWeight = 1.f;
	}
	AElectroFleet* F = Fleet();
	UStaticMeshComponent* T = F && DriveVi >= 0 ? F->TruckOf(DriveVi) : nullptr;
	if (bOn && T && !SteeringWheel)  // the steering wheel (make_cab.py's), at the van's hub
	{
		SteeringWheel = NewObject<UStaticMeshComponent>(this);
		SteeringWheel->SetStaticMesh(F->SteeringMesh ? F->SteeringMesh.Get() : LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Fleet/Cab/steering/StaticMeshes/steering.steering")));
		SteeringWheel->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		SteeringWheel->SetCastShadow(false);
		SteeringWheel->RegisterComponent();
	}
	if (bOn && T && !NavRT)
	{
		ClusterRT = UKismetRenderingLibrary::CreateRenderTarget2D(this, F->ClusterSize.X, F->ClusterSize.Y, RTF_RGBA8_SRGB, FLinearColor::Black);
		NavRT = UKismetRenderingLibrary::CreateRenderTarget2D(this, F->NavSize.X, F->NavSize.Y, RTF_RGBA8_SRGB, FLinearColor::Black);
	}
	if (T && F)  // (U62.17: the cab's set only from the seat)
	{
		F->ShowCab(T, bOn);
	}
	if (bOn && T && F && F->CabMesh)  // (U62.17: the cab its own component, out of the lighting's distance fields and shadows)
	{
		if (!CabComp)
		{
			CabComp = NewObject<UStaticMeshComponent>(this);
			CabComp->SetStaticMesh(F->CabMesh);
			CabComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			CabComp->SetCastShadow(false);
			CabComp->bAffectDistanceFieldLighting = false;
			CabComp->bAffectDynamicIndirectLighting = false;
			CabComp->RegisterComponent();
		}
		CabComp->AttachToComponent(T, FAttachmentTransformRules::KeepRelativeTransform);
		CabComp->SetRelativeTransform(FTransform::Identity);
	}
	if (CabComp)
	{
		CabComp->SetVisibility(bOn && T);
	}
	UStaticMeshComponent* CabC = CabComp && F && F->CabMesh ? CabComp.Get() : T;  // (the screens' and mirrors' slots: the cab's)
	if (bOn && T && F->bOwnCab)  // the model's own cab: its two screens get the live pictures (U62.1: the instrument one too)
	{
		// the mirrors: a camera on each pod looking back (and 10 deg out), its picture on the cab's mirror glass
		for (int32 k = 0; k < 2 && k < F->MirrorCams.Num(); ++k)
		{
			if (!MirrorCap[k])
			{
				MirrorRT[k] = UKismetRenderingLibrary::CreateRenderTarget2D(this, 192, 300, RTF_RGBA8_SRGB, FLinearColor::Black);
				MirrorCap[k] = NewObject<USceneCaptureComponent2D>(this);
				MirrorCap[k]->TextureTarget = MirrorRT[k];
				MirrorCap[k]->CaptureSource = ESceneCaptureSource::SCS_FinalColorLDR;
				MirrorCap[k]->FOVAngle = 34.f;
				MirrorCap[k]->bCaptureEveryFrame = false;
				MirrorCap[k]->bCaptureOnMovement = false;
				// (cheap: a mirror's small picture needs no reflections, fog or bloom; nothing past 80 m;
				// lower levels of detail: with all of it the two cost 14 ms a frame)
				MirrorCap[k]->LODDistanceFactor = 3.f;
				MirrorCap[k]->MaxViewDistanceOverride = 8000.f;
				MirrorCap[k]->bAlwaysPersistRenderingState = true;  // (its own exposure carried from one picture to the next)
				// (global illumination kept: without it a street in shadow was black in the mirror, "ayna problemli")
				for (const TCHAR* Off : {TEXT("LumenReflections"), TEXT("VolumetricFog"),
				                         TEXT("Fog"), TEXT("Bloom"), TEXT("AmbientOcclusion"), TEXT("DistanceFieldAO"), TEXT("ScreenSpaceReflections"),
				                         TEXT("MotionBlur"), TEXT("Particles"), TEXT("Decals")})
				{
					const int32 I = FEngineShowFlags::FindIndexByName(Off);
					if (I != INDEX_NONE)
					{
						MirrorCap[k]->ShowFlags.SetSingleFlag(I, false);
					}
				}
				MirrorCap[k]->RegisterComponent();
			}
			MirrorCap[k]->AttachToComponent(T, FAttachmentTransformRules::KeepRelativeTransform);
			// (behind the pod and a little out from it: inside it, it saw the pod's own inside)
			const float Out = k == 0 ? -1.f : 1.f;  // (Unreal's y: the left pod at -y)
			MirrorCap[k]->SetRelativeLocationAndRotation(F->MirrorCams[k] + FVector(-12.f, Out * 3.f, 0.f), FRotator(-4.f, 180.f - Out * 24.f, 0.f));  // (24 deg out: at 16 the van's own shaded flank took a third of the glass)
		}
		for (const auto& [Slot, RT] : {TPair<FName, UTextureRenderTarget2D*>(TEXT("cab_nav"), NavRT.Get()),
		                               TPair<FName, UTextureRenderTarget2D*>(TEXT("cab_cluster"), ClusterRT.Get()),
		                               TPair<FName, UTextureRenderTarget2D*>(TEXT("cab_mirror_l"), MirrorRT[0].Get()),
		                               TPair<FName, UTextureRenderTarget2D*>(TEXT("cab_mirror_r"), MirrorRT[1].Get())})
		{
			const int32 I = RT ? CabC->GetMaterialIndex(Slot) : INDEX_NONE;
			if (I != INDEX_NONE)
			{
				if (UMaterialInstanceDynamic* M = CabC->CreateDynamicMaterialInstance(I))
				{
					M->SetTextureParameterValue(TEXT("Screen"), RT);
				}
			}
		}
	}
	else if (bOn && T && !Dash)  // the cab (make_cab.py: the dashboard with its screens, the seats, the console, the door panels,
	{                       // the headliner; in the van's own frame)
		Dash = NewObject<UStaticMeshComponent>(this);
		Dash->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Fleet/Cab/cab/StaticMeshes/cab.cab")));
		Dash->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Dash->SetCastShadow(false);
		Dash->RegisterComponent();
		if (UMaterialInstanceDynamic* M = Dash->CreateDynamicMaterialInstance(Dash->GetMaterialIndex(TEXT("cab_cluster"))))
		{
			M->SetTextureParameterValue(TEXT("Screen"), ClusterRT);
		}
		if (UMaterialInstanceDynamic* M = Dash->CreateDynamicMaterialInstance(Dash->GetMaterialIndex(TEXT("cab_nav"))))
		{
			M->SetTextureParameterValue(TEXT("Screen"), NavRT);
		}
	}
	if (Dash && T)
	{
		Dash->AttachToComponent(T, FAttachmentTransformRules::KeepRelativeTransform);
		Dash->SetRelativeTransform(FTransform::Identity);
	}
	if (SteeringWheel && T && F)
	{
		SteeringWheel->AttachToComponent(T, FAttachmentTransformRules::KeepRelativeTransform);
		SteeringWheel->SetRelativeLocation(F->SteeringAt);
		SteeringWheel->SetRelativeScale3D(FVector::OneVector);
	}
	if (Dash)
	{
		Dash->SetVisibility(bOn && T && F && !F->bOwnCab);
	}
	if (SteeringWheel)
	{
		SteeringWheel->SetVisibility(bOn && T);
	}
	if (AElectroHUD* H = Hud())
	{
		H->bCockpit = bOn && T;
	}
	// U62: the exterior mirror pods hidden from the seat (the cab's pictures show the mirrors: through the side glass the
	// pods had been a second one beside them, "ayna problemli")
	if (T)
	{
		const int32 MS = T->GetMaterialIndex(TEXT("trk_mirror"));
		// (U73: held in the root set: a raw static pointer, it was gathered as garbage while no cab showed it, and the next
		// switch to the seat wrote through it, a crash in SetMaterial at 0x400)
		static UMaterialInterface* Hidden = [] { UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fleet/M_Hidden.M_Hidden")); if (M) { M->AddToRoot(); } return M; }();
		if (MS != INDEX_NONE && Hidden)
		{
			if (bOn && !PodMat)
			{
				PodMat = T->GetMaterial(MS);
				T->SetMaterial(MS, Hidden);
			}
			else if (!bOn && PodMat)
			{
				T->SetMaterial(MS, PodMat);
				PodMat = nullptr;
			}
		}
	}
}

// U75: a screen's glass: the sky's light across its upper part, strongest along the top, gone by the middle (drawn into
// the screen's picture; by day only: at night the cab is dark and the glass shows nothing)
static void ScreenGlass(UObject* Ctx, UCanvas* C, const FVector2D& Size)
{
	float Night = 0.f;
	if (TActorIterator<AElectroDayNight> It(Ctx->GetWorld()); It)
	{
		Night = It->NightNow();
	}
	const float A = .03f * (1.f - Night);
	if (A < .004f)
	{
		return;
	}
	const FLinearColor Top(.75f * A, .86f * A, A, 1.f), None(0.f, 0.f, 0.f, 1.f);  // (added on: it fades by its colour)
	FCanvasUVTri T0, T1;
	T0.V0_Pos = FVector2D(0.f, 0.f); T0.V1_Pos = FVector2D(Size.X, 0.f); T0.V2_Pos = FVector2D(Size.X, Size.Y * .3f);
	T0.V0_Color = Top; T0.V1_Color = Top; T0.V2_Color = None;
	T1.V0_Pos = FVector2D(0.f, 0.f); T1.V1_Pos = FVector2D(Size.X, Size.Y * .3f); T1.V2_Pos = FVector2D(0.f, Size.Y * .62f);
	T1.V0_Color = Top; T1.V1_Color = None; T1.V2_Color = None;
	FCanvasTriangleItem It(TArray<FCanvasUVTri>{T0, T1}, GWhiteTexture);
	It.BlendMode = SE_BLEND_Additive;
	C->DrawItem(It);
}

void AElectroFlyPawn::DrawNav()
{
	// the cab's navigation screen, live (U62.12: laid out as the user's cockpit picture's, wide): a strip on the left;
	// the city map round the van (north up, more of it ahead), the way to the stop along the route in the van's colour,
	// the stop, the van an arrow on its heading, the next turn in its corner; on the right two cards: the player's own
	// hand-overs (the day's beside them) and the next stop (how far, who, the turn; the hand-over's count-down)
	AElectroFleet* F = Fleet();
	AElectroHUD* H = Hud();
	if (!NavRT || !F || DriveVi < 0)
	{
		return;
	}
	UKismetRenderingLibrary::ClearRenderTarget2D(this, NavRT, FLinearColor(.004f, .006f, .012f, 1.f));
	UCanvas* C = nullptr;
	FVector2D Size;
	FDrawToRenderTargetContext Ctx;
	UKismetRenderingLibrary::BeginDrawCanvasToRenderTarget(this, NavRT, C, Size, Ctx);
	if (!C)
	{
		return;
	}
	UFont* Font = GEngine->GetLargeFont();
	// (the layout's unit: 500 px high on a 1500 px wide screen; on a narrower one (U62.26: the new cab's, 1.7 : 1) the
	// width decides, the map taller)
	const float K = FMath::Min(Size.Y / 500.f, Size.X / 1500.f);
	auto Text = [&](const FString& S, const FVector2D& At, float Scale, const FLinearColor& Col)
	{
		// (U74: the engine's vector font at the size drawn: the small bitmap font scaled up to 10 times was blurred and
		// blocky, "yazı fontları çok kalitesiz")
		static UFont* Roboto = [] { UFont* Fo = LoadObject<UFont>(nullptr, TEXT("/Engine/EngineFonts/Roboto.Roboto")); if (Fo) { Fo->AddToRoot(); } return Fo; }();
		FCanvasTextItem It(At, FText::FromString(S), Roboto ? Roboto : GEngine->GetLargeFont(), Col);  // (a text item needs a UFont; its size and face from the Slate font)
		if (Roboto)
		{
			It.SlateFontInfo = FSlateFontInfo(Roboto, FMath::Max(6, FMath::RoundToInt(11.f * Scale * K)), Scale >= 3.f ? FName("Bold") : FName("Regular"));
		}
		else
		{
			It.Scale = FVector2D(Scale * K, Scale * K);
		}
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
	const float StripW = 80.f * K, Pad = 14.f * K;
	const float CardX = Size.X * .62f, CardW = Size.X - CardX - Pad;
	const float MapX = StripW + Pad, MapW = CardX - Pad - MapX, MapY = Pad, MapH = Size.Y - 2.f * Pad;
	const AElectroFleet::FVehicle& V = F->Vehicles()[DriveVi];
	const FVector2D Van(DrivePos), Fwd(FMath::Cos(FMath::DegreesToRadians(DriveYaw)), FMath::Sin(FMath::DegreesToRadians(DriveYaw)));
	// the strip: the ELECTRO bolt and four dots, as the picture's icons
	Box(0.f, 0.f, StripW, Size.Y, FLinearColor(.012f, .016f, .028f, 1.f));
	Tri(FVector2D(StripW * .55f, 26.f * K), FVector2D(StripW * .3f, 62.f * K), FVector2D(StripW * .5f, 62.f * K), FLinearColor(.25f, .7f, 1.f));
	Tri(FVector2D(StripW * .5f, 56.f * K), FVector2D(StripW * .7f, 56.f * K), FVector2D(StripW * .45f, 96.f * K), FLinearColor(.25f, .7f, 1.f));
	for (int32 k = 0; k < 4; ++k)
	{
		FCanvasNGonItem Dot(FVector2D(StripW * .5f, (170.f + 80.f * k) * K), FVector2D(9.f, 9.f) * K, 16, FLinearColor(.45f, .52f, .62f));
		C->DrawItem(Dot);
	}
	// the map
	const float Width = 40000.f, Scale = MapW / Width, WidthV = MapH / Scale;
	const FVector2D Mid = Van + Fwd * Width * .14f;
	const FVector2D AreaMid(MapX + MapW * .5f, MapY + MapH * .5f);
	auto ToScreen = [&](const FVector2D& W) { return AreaMid + (W - Mid) * Scale; };
	float MX0 = 0.f, MY0 = 0.f, MSpan = 1.f;
	if (UTexture2D* Map = H ? H->MapTexture(MX0, MY0, MSpan) : nullptr)
	{
		const FVector2D UV0((Mid.X - Width * .5f - MX0) / MSpan, (Mid.Y - WidthV * .5f - MY0) / MSpan);
		FCanvasTileItem It(FVector2D(MapX, MapY), Map->GetResource(), FVector2D(MapW, MapH), UV0, UV0 + FVector2D(Width, WidthV) / MSpan, FLinearColor(.5f, .72f, .78f));  // (U63: brighter, "panel bilgileri sönük")
		It.BlendMode = SE_BLEND_Opaque;
		C->DrawItem(It);
	}
	const FLinearColor Col = V.Colour, Cyan(.25f, .85f, 1.f);
	const AElectroFleet::FNode* Goal = F->DriverGoal();
	auto Inside = [&](const FVector2D& P) { return P.X > MapX && P.X < MapX + MapW && P.Y > MapY && P.Y < MapY + MapH; };
	if (Goal && V.Samples.IsValidIndex(F->GuideFrom()) && V.Samples.IsValidIndex(F->GuideTo()))
	{
		FVector2D Last = Van;
		for (int32 k = F->GuideFrom() + 1; k <= F->GuideTo(); ++k)
		{
			const FVector2D P(V.Samples[k].P);
			if (FVector2D::Distance(P, Last) > 300.f || k == F->GuideTo())
			{
				if (Inside(ToScreen(Last)) && Inside(ToScreen(P)))
				{
					Line(ToScreen(Last), ToScreen(P), 9.f * K, Cyan);
				}
				Last = P;
			}
		}
		const FVector2D G = ToScreen(FVector2D(Goal->Kerb.Z != 0.f ? Goal->Kerb : Goal->Pos));
		if (Inside(G))
		{
			FCanvasNGonItem Ring(G, FVector2D(16.f, 16.f) * K, 24, FLinearColor::White);
			C->DrawItem(Ring);
			FCanvasNGonItem Dot(G, FVector2D(10.f, 10.f) * K, 24, Goal->Kind == 's' ? FLinearColor(.1f, .75f, .3f) : Col);
			C->DrawItem(Dot);
		}
	}
	{  // the van: an arrow on its heading, white edged
		const FVector2D P = ToScreen(Van), Side(-Fwd.Y, Fwd.X);
		Tri(P + Fwd * 26.f * K, P - Fwd * 16.f * K + Side * 18.f * K, P - Fwd * 16.f * K - Side * 18.f * K, FLinearColor::White);
		Tri(P + Fwd * 19.f * K, P - Fwd * 10.f * K + Side * 12.f * K, P - Fwd * 10.f * K - Side * 12.f * K, Cyan);
	}
	// the next turn in the map's corner
	const int32 TSide = F->TurnSide();
	const bool bTurn = Goal && TSide != 0 && F->TurnM() >= 0.f && F->TurnM() < F->GoalM();
	if (Goal)
	{
		Box(MapX, MapY, 340.f * K, 150.f * K, FLinearColor(.01f, .015f, .03f, .88f));
		const FVector2D O(MapX + 56.f * K, MapY + 118.f * K);
		const FLinearColor W(.95f, .97f, 1.f);
		if (bTurn)
		{
			const FVector2D Knee = O + FVector2D(0.f, -40.f * K), Tip = Knee + FVector2D(TSide * 26.f * K, 0.f);
			Line(O, Knee, 10.f * K, W);
			Line(Knee, Tip, 10.f * K, W);
			Tri(Tip + FVector2D(TSide * 18.f * K, 0.f), Tip + FVector2D(0.f, -15.f * K), Tip + FVector2D(0.f, 15.f * K), W);
		}
		else
		{
			Line(O, O + FVector2D(0.f, -44.f * K), 10.f * K, W);
			Tri(O + FVector2D(0.f, -66.f * K), O + FVector2D(-15.f * K, -44.f * K), O + FVector2D(15.f * K, -44.f * K), W);
		}
		Text(bTurn ? Metres(F->TurnM()) : Metres(F->GoalM()), FVector2D(MapX + 110.f * K, MapY + 16.f * K), 3.2f, W);
		Text(bTurn ? (TSide > 0 ? TEXT("sağa dön") : TEXT("sola dön")) : TEXT("düz devam"), FVector2D(MapX + 110.f * K, MapY + 86.f * K), 2.7f, FLinearColor(.88f, .92f, 1.f));
	}
	// the cards
	// (U63: larger and brighter, "tam okunmuyor")
	const FLinearColor Card(.05f, .085f, .12f, 1.f), Label(.93f, .96f, 1.f), Big(1.f, 1.f, 1.f);
	const float C1Y = Pad, CH = (Size.Y - 3.f * Pad) * .5f, C2Y = C1Y + CH + Pad;
	Box(CardX, C1Y, CardW, CH, Card);
	Text(TEXT("Senin teslimatın"), FVector2D(CardX + 24.f * K, C1Y + 20.f * K), 3.1f, Label);
	Text(FString::FromInt(F->HandedOver()), FVector2D(CardX + 24.f * K, C1Y + 78.f * K), 7.4f, FLinearColor(.45f, 1.f, .55f));
	Text(FString::Printf(TEXT("gün: %d / %d müşteri"), F->Served(F->Minute()), F->CustomerCount()), FVector2D(CardX + 24.f * K, C1Y + 230.f * K), 3.0f, Label);
	Box(CardX, C2Y, CardW, CH, Card);
	Box(CardX, C2Y, 6.f * K, CH, Cyan);
	const FString What = !Goal ? TEXT("Tur bitti") : Goal->Kind == 'c' ? FString::Printf(TEXT("Müşteri %s"), *Goal->Id) : Goal->Kind == 's' ? TEXT("Şarj durağı") : TEXT("Depo");
	if (F->HandOver() >= 0.f)
	{
		Text(TEXT("Teslim ediliyor"), FVector2D(CardX + 24.f * K, C2Y + 20.f * K), 3.1f, FLinearColor(.45f, 1.f, .55f));
		Text(FString::Printf(TEXT("%.0f sn"), FMath::CeilToFloat((1.f - F->HandOver()) * 5.f)), FVector2D(CardX + 24.f * K, C2Y + 78.f * K), 7.4f, Big);
		Text(TEXT("kıpırdama"), FVector2D(CardX + 24.f * K, C2Y + 230.f * K), 3.0f, Label);
	}
	else if (Goal)
	{
		Text(FString::Printf(TEXT("Sıradaki: %s"), *What), FVector2D(CardX + 24.f * K, C2Y + 20.f * K), 3.0f, Label);
		Text(Metres(F->GoalM()), FVector2D(CardX + 24.f * K, C2Y + 78.f * K), 7.4f, Big);
		Text(F->GoalM() < 15.f && Goal->Kind == 'c' ? TEXT("dur: 5 sn bekle") : F->GuideOnRoute() ? TEXT("yol boyunca") : TEXT("kuş uçuşu  ·  rotaya dön"), FVector2D(CardX + 24.f * K, C2Y + 230.f * K), 3.0f, Label);
	}
	else
	{
		Text(What, FVector2D(CardX + 24.f * K, C2Y + 60.f * K), 4.2f, Big);
	}
	ScreenGlass(this, C, Size);
	UKismetRenderingLibrary::EndDrawCanvasToRenderTarget(this, Ctx);
}

void AElectroFlyPawn::DrawCluster(float Soc, bool bCharging)
{
	// the cab's instrument screen, live (U62.12: as the cockpit picture's, wide): the way ahead on the left (straight or
	// the next turn), the speed large in the middle with the gear under it, the battery's share on an arc and the range
	// it leaves on the right; under them charging or empty
	AElectroFleet* F = Fleet();
	if (!ClusterRT || !F)
	{
		return;
	}
	UKismetRenderingLibrary::ClearRenderTarget2D(this, ClusterRT, FLinearColor(.003f, .006f, .012f, 1.f));
	UCanvas* C = nullptr;
	FVector2D Size;
	FDrawToRenderTargetContext Ctx;
	UKismetRenderingLibrary::BeginDrawCanvasToRenderTarget(this, ClusterRT, C, Size, Ctx);
	if (!C)
	{
		return;
	}
	const float K = FMath::Min(Size.Y / 310.f, Size.X / 1000.f);  // (U62.26: the new cab's screen, 2.4 : 1)
	auto Text = [&](const FString& S, const FVector2D& At, float Scale, const FLinearColor& Col)
	{
		static UFont* Roboto = [] { UFont* Fo = LoadObject<UFont>(nullptr, TEXT("/Engine/EngineFonts/Roboto.Roboto")); if (Fo) { Fo->AddToRoot(); } return Fo; }();
		FCanvasTextItem It(At, FText::FromString(S), Roboto ? Roboto : GEngine->GetLargeFont(), Col);  // (a text item needs a UFont; its size and face from the Slate font)
		if (Roboto)
		{
			It.SlateFontInfo = FSlateFontInfo(Roboto, FMath::Max(6, FMath::RoundToInt(11.f * Scale * K)), Scale >= 3.f ? FName("Bold") : FName("Regular"));
		}
		else
		{
			It.Scale = FVector2D(Scale * K, Scale * K);
		}
		It.bCentreX = It.bCentreY = true;
		C->DrawItem(It);
	};
	auto Wide = [&](const FString& S, float Scale)  // (how wide Text draws it, px)
	{
		const FSlateFontInfo Fi(LoadObject<UFont>(nullptr, TEXT("/Engine/EngineFonts/Roboto.Roboto")), FMath::Max(6, FMath::RoundToInt(11.f * Scale * K)), Scale >= 3.f ? FName("Bold") : FName("Regular"));
		return FSlateApplication::IsInitialized() ? float(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(S, Fi).X) : 7.f * Scale * K * S.Len();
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
	const float Kmh = FMath::Abs(DriveSpeed) * .036f;
	const TCHAR Gear = DriveSpeed < -5.f || (DriveSpeed <= 5.f && Throttle < 0.f) ? 'R' : (FMath::Abs(DriveSpeed) <= 5.f && Throttle == 0.f ? 'P' : 'D');
	// (U63: larger and brighter, "panel bilgileri sönük ve tam okunmuyor")
	const FLinearColor White(1.f, 1.f, 1.f), Dim(.84f, .9f, .96f), Cyan(.2f, .92f, 1.f), Red(1.f, .25f, .15f);
	const float X = Size.X;
	// the way ahead (U75: a road, not two bare lines): its surface, thin edges, the centre's dashes running towards the
	// van at its speed, closer together and thinner up the screen
	const FVector2D L0(X * .085f, Size.Y * .9f), L1(X * .185f, Size.Y * .24f), R0(X * .315f, Size.Y * .9f), R1(X * .215f, Size.Y * .24f);
	Tri(L0, L1, R1, FLinearColor(.03f, .055f, .1f));
	Tri(L0, R1, R0, FLinearColor(.03f, .055f, .1f));
	Line(L0, L1, 3.f * K, Dim);
	Line(R0, R1, 3.f * K, Dim);
	{
		static float Phase = 0.f;
		Phase = FMath::Frac(Phase + Kmh / 3.6f * .2f / 9.f);  // (a dash and its gap 9 m; drawn five times a second)
		auto Along = [](float T) { return 1.f - FMath::Pow(1.f - T, 2.2f); };  // (0 at the van, 1 far ahead: perspective)
		for (int32 k = 0; k < 6; ++k)
		{
			const float T0 = (k - Phase) / 6.f, T1 = T0 + .07f;
			if (T1 <= 0.f || T0 >= 1.f)
			{
				continue;
			}
			const float U0 = Along(FMath::Max(T0, 0.f)), U1 = Along(FMath::Min(T1, 1.f));
			const FVector2D M0 = (L0 + R0) * .5f, M1 = (L1 + R1) * .5f;
			Line(FMath::Lerp(M0, M1, U0), FMath::Lerp(M0, M1, U1), FMath::Lerp(5.f, 1.5f, U0) * K, FLinearColor(.5f, .56f, .64f));
		}
	}
	const int32 TSide = F->TurnSide();
	const bool bTurn = F->DriverGoal() && TSide != 0 && F->TurnM() >= 0.f && F->TurnM() < 300.f;
	const FVector2D A(X * .2f, Size.Y * .62f);
	if (bTurn)
	{
		Line(A + FVector2D(0.f, 40.f * K), A, 9.f * K, Cyan);
		Line(A, A + FVector2D(TSide * 40.f * K, 0.f), 9.f * K, Cyan);
		Tri(A + FVector2D(TSide * 64.f * K, 0.f), A + FVector2D(TSide * 40.f * K, -18.f * K), A + FVector2D(TSide * 40.f * K, 18.f * K), Cyan);
	}
	else
	{
		Tri(A + FVector2D(0.f, -42.f * K), A + FVector2D(-26.f * K, 2.f * K), A + FVector2D(26.f * K, 2.f * K), Cyan);
		Line(A + FVector2D(0.f, 0.f), A + FVector2D(0.f, 44.f * K), 10.f * K, Cyan);  // (U75: an arrow with its stem)
	}
	// the speed and the gear
	Text(FString::FromInt(FMath::RoundToInt(Kmh)), FVector2D(X * .5f, Size.Y * .36f), 10.5f, White);
	Text(TEXT("km/sa"), FVector2D(X * .5f, Size.Y * .68f), 2.7f, Dim);
	// (U63: the gear beside the speed: under it the wheel's hub hid it from the seat)
	// (U74: right of the speed's own width, whatever its digits, and no further than the battery's arc: at a fixed place
	// it ran into three digits, "D işareti bazen yazıyla karışıyor")
	{
		const FString Sp = FString::FromInt(FMath::RoundToInt(Kmh)), Gs = FString::Printf(TEXT("%c"), Gear);
		const float Gx = X * .5f + Wide(Sp, 10.5f) * .5f + 14.f * K + Wide(Gs, 3.8f) * .5f;
		Text(Gs, FVector2D(Gx, Size.Y * .24f), 3.8f, Gear == 'R' ? FLinearColor(1.f, .55f, .15f) : Cyan);
	}
	// the battery: its share on an arc, the share and the range
	const float Share = F->Battery() > 0.f ? FMath::Clamp(Soc / F->Battery(), 0.f, 1.f) : 0.f;
	const FVector2D Ctr(X * .78f, Size.Y * .62f);
	const float Rad = Size.Y * .42f;
	for (int32 k = 0; k < 40; ++k)
	{
		const float A0 = FMath::DegreesToRadians(200.f + 140.f * k / 40.f), A1 = FMath::DegreesToRadians(200.f + 140.f * (k + 1) / 40.f);
		const bool bOn = (k + .5f) / 40.f <= Share;
		Line(Ctr + FVector2D(FMath::Cos(A0), FMath::Sin(A0)) * Rad, Ctr + FVector2D(FMath::Cos(A1), FMath::Sin(A1)) * Rad, 18.f * K,
		     bOn ? (Share < .2f ? Red : Cyan) : FLinearColor(.13f, .16f, .22f));
	}
	Text(FString::Printf(TEXT("%%%d"), FMath::FloorToInt(Share * 100.f)), FVector2D(Ctr.X, Ctr.Y - Rad * .2f), 4.6f, White);
	const float Range = F->ConsumptionKwhKm() > 0.f ? Soc / F->ConsumptionKwhKm() : 0.f;
	Text(FString::Printf(TEXT("%s km"), *FString::Printf(TEXT("%.0f"), Range)), FVector2D(Ctr.X, Ctr.Y + Rad * .38f), 3.1f, Dim);
	if (bCharging)
	{
		Text(FString::Printf(TEXT("ŞARJ  ·  %.0f kW"), F->ChargerKw()), FVector2D(X * .78f, Size.Y * .1f), 2.f, FLinearColor(.2f, 1.f, .45f));  // (over the arc: the wheel hides the foot)
	}
	else if (Share <= 0.f)
	{
		Text(TEXT("BATARYA BİTTİ"), FVector2D(X * .78f, Size.Y * .1f), 2.f, Red);
	}
	ScreenGlass(this, C, Size);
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
	PlayerInputComponent->BindKey(EKeys::S, IE_Pressed, this, &AElectroFlyPawn::MapSearch).bConsumeInput = false;  // (S also walks back)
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
	PlayerInputComponent->BindKey(EKeys::E, IE_Pressed, this, &AElectroFlyPawn::Ride).bConsumeInput = false;  // (flying, E still goes up)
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

void AElectroFlyPawn::MapSearch()
{
	if (AElectroHUD* H = Hud(); H && H->IsMapOpen())  // (closed, S moves as before)
	{
		H->OpenSearch();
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
	if (RideBoat >= 0)  // off the tram first
	{
		Ride();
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
	if (RideBoat >= 0)  // off the tram first
	{
		Ride();
	}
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
	if (RideBoat >= 0)  // off the tram first
	{
		Ride();
	}
	if (DriveVi >= 0)  // out: on foot beside it, on the nearest pavement; the vehicle back on its timetable
	{
		const FVector Left = FRotator(0.f, DriveYaw - 90.f, 0.f).Vector();
		SetActorLocation(DrivePos + Left * 250.f + FVector(0, 0, 165.f));
		Cockpit(false);
		DriveSoundOff();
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

// U81.7: the tram (the executor's battery tram, make_tram34.py): its floor 80 cm over the rails, the aisle between the
// benches (cm in the car's frame: x along it, y across), the doors at both ends of the saloon
static constexpr float TramFloor = 80.f, TramAisleX = 260.f, TramAisleY = 35.f, TramDoorOut = 190.f;

void AElectroFlyPawn::Ride()
{
	AElectroBoats* Bo = The<AElectroBoats>(GetWorld());
	if (!Bo)
	{
		return;
	}
	if (RideBoat >= 0)  // off: out of the door on the side one stands, onto the street
	{
		if (const UStaticMeshComponent* T = Bo->BoatComp(RideBoat))
		{
			const float Side = RideLocal.Y >= 0.f ? 1.f : -1.f;
			const float X = RideLocal.X >= 0.f ? 220.f : -220.f;
			SetActorLocation(T->GetComponentTransform().TransformPosition(FVector(X, Side * TramDoorOut, 0.f)) + FVector(0, 0, 165.f));
		}
		LastGood = GetActorLocation();
		RideBoat = -1;
		RemoveTickPrerequisiteActor(Bo);
		bThird = bRideThird;
		UpdateView();
		Say(3, TEXT("Tramvaydan indin (yanında E: bin)"));
		return;
	}
	if (!bWalk || DriveVi >= 0)  // (flying, E is the way up)
	{
		return;
	}
	const int32 i = Bo->TramNear(GetActorLocation() - FVector(0, 0, 165.f), 300.f);
	const UStaticMeshComponent* T = Bo->BoatComp(i);
	if (!T)
	{
		Say(3, TEXT("Yakında tramvay yok: tramvayın yanına gel, E'ye bas"));
		return;
	}
	const FTransform X = T->GetComponentTransform();
	const FVector L = X.InverseTransformPosition(GetActorLocation());
	RideBoat = i;
	RideLocal = FVector(FMath::Clamp(L.X, -TramAisleX, TramAisleX), FMath::Clamp(L.Y, -TramAisleY, TramAisleY), TramFloor + 165.f);
	RideYaw = X.Rotator().Yaw;
	RideSet = X.TransformPosition(RideLocal);
	SetActorLocation(RideSet);
	AddTickPrerequisiteActor(Bo);  // (moved after the tram each frame: no lag behind it)
	bRideThird = bThird;
	bThird = false;
	UpdateView();
	Say(3, TEXT("Tramvaydasın: W A S D içinde yürü, C kamera (E: in)"));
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

void AElectroFlyPawn::DriveSound(float Dt, float Acc)
{
	if (!MotorComp)  // the first time: make_sounds.py's two loops (import_drive_sound.py)
	{
		auto Make = [this](const TCHAR* Path) -> UAudioComponent*
		{
			USoundBase* S = LoadObject<USoundBase>(nullptr, Path);
			if (!S)
			{
				return nullptr;
			}
			UAudioComponent* A = NewObject<UAudioComponent>(this);
			A->SetSound(S);
			A->bAllowSpatialization = false;
			A->bAutoActivate = false;
			A->SetupAttachment(RootComponent);
			A->RegisterComponent();
			A->SetVolumeMultiplier(.001f);
			return A;
		};
		MotorComp = Make(TEXT("/Game/Sound/ev_motor.ev_motor"));
		RoadComp = Make(TEXT("/Game/Sound/ev_road.ev_road"));
		UE_LOG(LogTemp, Display, TEXT("Drive sound: motor %s, road %s"), MotorComp ? TEXT("on") : TEXT("missing"), RoadComp ? TEXT("on") : TEXT("missing"));
	}
	// U62.18: as an electric van sounds inside: silent standing; the whine faint, its pitch rising to 40 km/h and then
	// held, a little louder pulling or braking on the motor (eased over a second: no wavering at a steady speed); the
	// road's roar rising to 60 km/h and then held ("belli bir hıza geldikten sonra sabit olmalı")
	const float V = FMath::Clamp(FMath::Abs(DriveSpeed) / 2780.f, 0.f, 1.f);  // 0 standing, 1 at 100 km/h
	const float Pull = Throttle > 0.f ? FMath::Clamp(Acc / 270.f, 0.f, 1.f) : 0.f;  // the motor pulling
	const float Regen = V > .005f ? FMath::Clamp(-Acc / 600.f, 0.f, 1.f) : 0.f;  // braking on the motor (lifting off: 0.5)
	Load = FMath::FInterpTo(Load, FMath::Max(Pull, Regen * .7f), Dt, 1.5f);
	const float In = bCockpit ? 1.f : .7f;  // (from behind the van a little quieter)
	const float Low = FMath::Clamp(V / .4f, 0.f, 1.f), Mid = FMath::SmoothStep(0.f, .6f, V);
	// U62.25: no motor whine at all, as in a real electric van's cab ("sivrisinek vızıltısı gibi çok sinir bozucu ...
	// gerçek araçlarda nasılsa öyle yapalım"): only the tyres on the road
	MotorVol = 0.f;
	MotorPitch = FMath::FInterpTo(MotorPitch, .5f + .8f * Low, Dt, 3.f);
	RoadVol = FMath::FInterpTo(RoadVol, In * .26f * Mid, Dt, 2.f);
	if (RoadComp && !RoadComp->IsPlaying())
	{
		RoadComp->Play();
	}
	if (MotorComp && MotorComp->IsPlaying())
	{
		MotorComp->Stop();
	}
	if (MotorComp)
	{
		MotorComp->SetVolumeMultiplier(FMath::Max(MotorVol, .001f));
		MotorComp->SetPitchMultiplier(MotorPitch);
	}
	if (RoadComp)
	{
		RoadComp->SetVolumeMultiplier(FMath::Max(RoadVol, .001f));
		RoadComp->SetPitchMultiplier(.85f + .25f * Mid);
	}
	SoundLogAt += Dt;
	if (SoundLogAt > 2.f)  // (for checking: the log every 2 s)
	{
		SoundLogAt = 0.f;
		UE_LOG(LogTemp, Display, TEXT("Drive sound: %.0f km/h, acc %.0f cm/s2, motor %.2f at pitch %.2f, road %.2f"), FMath::Abs(DriveSpeed) * .036f, Acc, MotorVol, MotorPitch, RoadVol);
	}
}

void AElectroFlyPawn::DriveSoundOff()
{
	for (UAudioComponent* A : {MotorComp.Get(), RoadComp.Get()})
	{
		if (A)
		{
			A->Stop();
		}
	}
	MotorVol = RoadVol = 0.f;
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
		Acc = DriveSpeed > 1.f ? -1000.f : 160.f * Throttle;  // (U62.6: a little firmer, 10 m/s²)
	}
	else
	{
		Acc = -FMath::Sign(DriveSpeed) * FMath::Min(300.f, FMath::Abs(DriveSpeed) / FMath::Max(Dt, 1e-3f));  // (U62.6: the motor's regenerative braking, 3 m/s²)
	}
	const float Was = DriveSpeed;
	DriveSpeed = FMath::Clamp(DriveSpeed + Acc * Dt, -330.f, Max);
	DriveSound(Dt, Acc);
	// the wheels turn up to 32° at a crawl, 9° at 50 km/h, 6° from 58 km/h, and back when let go; a 3 m wheelbase
	// (U66: and no faster than 25°/s, the steering wheel's 300°/s at its ratio of 12, a driver's brisk hand: eased only,
	// the wheel had spun at up to 1.900°/s, "direksiyon aşırı hızlı dönüyor")
	{
		const float Want = Steer * FMath::Lerp(32.f, 6.f, FMath::Clamp(FMath::Abs(DriveSpeed) / 1600.f, 0.f, 1.f));
		// (U72: 60°/s and eased faster, 9: at 25°/s the wheels took 0.9 s to a crawl's lock and the van turned late,
		// "dönüşlerde direksiyon çok geç tepki veriyor"; the steering wheel shown at a ratio of 9, as a van's quick rack,
		// so it turns at most 540°/s, not U66's 1.900)
		const float Eased = FMath::FInterpTo(Wheel, Want, Dt, 9.f);
		Wheel += FMath::Clamp(Eased - Wheel, -60.f * Dt, 60.f * Dt);
	}
	const float YawWas = DriveYaw;
	DriveYaw += FMath::RadiansToDegrees(DriveSpeed / 300.f * FMath::Tan(FMath::DegreesToRadians(Wheel))) * Dt;
	const FVector Fwd = FRotator(0.f, DriveYaw, 0.f).Vector();
	const FVector Rt(-Fwd.Y, Fwd.X, 0.f);
	FCollisionQueryParams Q(TEXT("ElectroDrive"), true, this);
	Q.AddIgnoredActor(F);
	// (U67: not the people or the traffic's cars: someone walking by had pushed the van sideways off them, standing too,
	// and the view from the seat shook, "aracın titrediğini gördüm"; they stop it ahead instead, below)
	for (TActorIterator<AElectroCrowd> It(GetWorld()); It; ++It)
	{
		Q.AddIgnoredActor(*It);
	}
	for (TActorIterator<AElectroTraffic> It(GetWorld()); It; ++It)
	{
		Q.AddIgnoredActor(*It);
	}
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
	static int32 CrowdAhead = [] { int32 N = 0; FParse::Value(FCommandLine::Get(), TEXT("-CrowdAhead="), N); return N; }();
	if (Crowd && CrowdAhead > 0 && GetWorld()->GetTimeSeconds() > 34.f)  // (the unattended shots: people put in its way)
	{
		Crowd->PutAhead(DrivePos, Fwd * Dir, CrowdAhead);
		CrowdAhead = 0;
	}
	static const bool bCrowdOld = FParse::Param(FCommandLine::Get(), TEXT("CrowdOld"));
	if (Crowd && (bCrowdOld || FMath::Abs(DriveSpeed) > 50.f || Throttle != 0.f))
	{
		// whoever is in its way, from 1.5 m behind its rear to where it is in 2.5 seconds (at least 6 m past the nose),
		// 1.5 m each side of its line: they get out of it (U67: only while it moves or is about to: standing, they had
		// fled it and turned back, to and fro beside it; standing, it is an obstacle they walk round, AElectroCrowd)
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
	// U71: the van's body itself never into anything (a bin, a bollard, a post, a parked car, a wall): its box (4.3 x 2 m,
	// from 40 cm over the road to 1.9 m) at the new place against the city and its props; into something, it stays where
	// it was (unless it already stood in it: then it may move out). The rays alone had let a litter bin between them,
	// and it stood in the passenger's seat ("yan koltukta saçma sapan bişey var")
	{
		// (the box leaning with the road under its axles: level, on Istanbul's steep streets its rear had cut the road behind
		// and the van stood still going downhill)
		auto BodyPose = [&](const FVector& At, float Yaw, FVector& Mid, FQuat& Rot)
		{
			const FVector F2 = FRotator(0.f, Yaw, 0.f).Vector();
			FHitResult Hg;
			float Zf = At.Z, Zr = At.Z;
			if (GetWorld()->LineTraceSingleByChannel(Hg, At + F2 * 150.f + FVector(0, 0, 150.f), At + F2 * 150.f - FVector(0, 0, 300.f), ECC_Visibility, Q))
			{
				Zf = Hg.ImpactPoint.Z;
			}
			if (GetWorld()->LineTraceSingleByChannel(Hg, At - F2 * 150.f + FVector(0, 0, 150.f), At - F2 * 150.f - FVector(0, 0, 300.f), ECC_Visibility, Q))
			{
				Zr = Hg.ImpactPoint.Z;
			}
			const float P = FMath::RadiansToDegrees(FMath::Atan2(Zf - Zr, 300.f));
			Rot = FRotator(P, Yaw, 0.f).Quaternion();
			Mid = FVector(At.X, At.Y, (Zf + Zr) * .5f) + Rot.RotateVector(FVector(0, 0, 120.f));
		};
		// (U73: against the street's things only (bins, bollards, benches, posts, parked cars: AElectroInstances); the
		// city's own blocks, the ground and the buildings in one mesh per square, had stopped it on a plain road, "bu yolda
		// bir problem var geçmiyor"; their walls stop it by the rays ahead and push it off at the sides, as before)
		auto BodyIn = [&](const FVector& At, float Yaw)
		{
			FVector Mid;
			FQuat Rot;
			BodyPose(At, Yaw, Mid, Rot);
			TArray<FOverlapResult> Ov;
			GetWorld()->OverlapMultiByChannel(Ov, Mid, Rot, ECC_Visibility, FCollisionShape::MakeBox(FVector(205.f, 98.f, 70.f)), Q);
			for (const FOverlapResult& O : Ov)
			{
				if (O.bBlockingHit && Cast<AElectroInstances>(O.GetActor()))
				{
					return true;
				}
			}
			// U76: nor into another vehicle: the fleet's other vans (standing or on their way) and the traffic's cars,
			// box against box on the ground ("araçların birbirinin içine girmesini düzelt")
			static const bool bVanOld = FParse::Param(FCommandLine::Get(), TEXT("VanOld"));  // (-VanOld: as before U76, to compare)
			if (bVanOld)
			{
				return false;
			}
			FElectroBody Me;
			Me.Mid = FVector(At.X, At.Y, Mid.Z - 120.f);
			Me.Fwd = FRotator(0.f, Yaw, 0.f).Vector();
			Me.HalfLen = 215.f;
			Me.HalfW = 100.f;
			for (int32 v = 0; v < F->Vehicles().Num(); ++v)
			{
				const UStaticMeshComponent* Tv = v != DriveVi ? F->TruckOf(v) : nullptr;
				if (Tv && Tv->IsVisible() && FVector::DistSquared2D(Tv->GetComponentLocation(), At) < 700.f * 700.f)
				{
					FElectroBody Bd;
					Bd.Mid = Tv->GetComponentLocation();
					Bd.Fwd = FRotator(0.f, Tv->GetComponentRotation().Yaw, 0.f).Vector();
					Bd.HalfLen = 215.f;
					Bd.HalfW = 100.f;
					if (ElectroBodiesOverlap(Me, Bd))
					{
						return true;
					}
				}
			}
			static TWeakObjectPtr<AElectroTraffic> Cars;
			if (!Cars.IsValid())
			{
				if (TActorIterator<AElectroTraffic> It(GetWorld()); It)
				{
					Cars = *It;
				}
			}
			if (Cars.IsValid())
			{
				TArray<FElectroBody> Near;
				Cars->CarBodies(At, 800.f, Near);
				for (const FElectroBody& Bd : Near)
				{
					if (ElectroBodiesOverlap(Me, Bd))
					{
						return true;
					}
				}
			}
			return false;
		};
		if (FVector::DistSquared2D(Next, DrivePos) > 1.f || DriveYaw != YawWas)
		{
			if (BodyIn(Next, DriveYaw) && !BodyIn(DrivePos, YawWas))
			{
				const FVector NextTry = Next;
				const float YawTry = DriveYaw;
				Next = DrivePos;
				DriveYaw = YawWas;
				DriveSpeed = 0.f;
				static double LastLog = -10.;
				if (GetWorld()->GetTimeSeconds() - LastLog > 2.)
				{
					LastLog = GetWorld()->GetTimeSeconds();
					TArray<FOverlapResult> Ov;
					FVector Mid;
					FQuat Rot;
					BodyPose(NextTry, YawTry, Mid, Rot);
					GetWorld()->OverlapMultiByChannel(Ov, Mid, Rot, ECC_Visibility, FCollisionShape::MakeBox(FVector(205.f, 98.f, 70.f)), Q);
					FString Names;
					for (const FOverlapResult& O : Ov)
					{
						const UStaticMeshComponent* Sm = Cast<UStaticMeshComponent>(O.GetComponent());
						Names += FString::Printf(TEXT(" %s/%s#%d (%s, its box %s)"), *GetNameSafe(O.GetActor()), *GetNameSafe(O.GetComponent()), O.ItemIndex,
							Sm ? *GetNameSafe(Sm->GetStaticMesh()) : TEXT("-"), O.GetComponent() ? *O.GetComponent()->Bounds.BoxExtent.ToString() : TEXT("-"));
					}
					FString Parts;
					for (const FVector& Off : {FVector(-150, 0, -45), FVector(-50, 0, -45), FVector(50, 0, -45), FVector(150, 0, -45), FVector(-150, 0, 45), FVector(-50, 0, 45), FVector(50, 0, 45), FVector(150, 0, 45)})
					{
						for (const float Sd : {-60.f, 60.f})
						{
							const bool bHit = GetWorld()->OverlapBlockingTestByChannel(Mid + Rot.RotateVector(Off + FVector(0, Sd, 0)), Rot, ECC_Visibility, FCollisionShape::MakeBox(FVector(50.f, 38.f, 25.f)), Q);
							Parts += bHit ? TEXT("X") : TEXT(".");
						}
						Parts += TEXT(" ");
					}
					UE_LOG(LogTemp, Display, TEXT("Drive: the van's body would go into%s at %s, pitch %.1f; cells (rear..front, low then high; left right): %s"), *Names, *NextTry.ToString(), Rot.Rotator().Pitch, *Parts);
				}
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
			// (-CockpitYaw=, -CockpitPitchAdd=: the unattended shots' look round from the seat)
			static const float LookYawAdd = [] { float A = 0.f; FParse::Value(FCommandLine::Get(), TEXT("-CockpitYaw="), A); return A; }();
			static const float LookPitchAdd = [] { float A = 0.f; FParse::Value(FCommandLine::Get(), TEXT("-CockpitPitchAdd="), A); return A; }();
			R = FMath::RInterpTo(R, FRotator(bCockpit ? F->CockpitPitch + LookPitchAdd : -10.f, DriveYaw + (bCockpit ? LookYawAdd : 0.f), 0.f), Dt, 2.5f);
		}
		R.Pitch = FMath::ClampAngle(R.Pitch, -40.f, bCockpit ? F->CockpitPitchUp : 8.f);
		if (bCockpit)  // (U62.17: from the seat, only as far as the cab's pictures go; Unreal's yaw: more is to the right)
		{
			const float Turn = FMath::Clamp(FMath::FindDeltaAngleDegrees(DriveYaw, R.Yaw), -F->CockpitYawLeft, F->CockpitYawRight);
			R.Yaw = DriveYaw + Turn;
			const TArray<FVector2D>& PM = F->CockpitPitchMin;
			if (PM.Num() > 1)  // (the look down: as far as the pictures go at this turn; a taller view sees more below)
			{
				float Lowest = PM.Last().Y;
				for (int32 k = 0; k + 1 < PM.Num(); ++k)
				{
					if (Turn <= PM[k + 1].X)
					{
						Lowest = FMath::Lerp(PM[k].Y, PM[k + 1].Y, FMath::Clamp((Turn - PM[k].X) / FMath::Max(PM[k + 1].X - PM[k].X, 1e-3), 0.f, 1.f));
						break;
					}
				}
				FVector2D VS(16.f, 9.f);
				if (GEngine && GEngine->GameViewport)
				{
					GEngine->GameViewport->GetViewportSize(VS);
				}
				const float Half = FMath::RadiansToDegrees(FMath::Atan(1.f / FMath::Max(VS.X / FMath::Max(VS.Y, 1.f), .5f)));
				Lowest += Half - FMath::RadiansToDegrees(FMath::Atan(9.f / 16.f));
				R.Pitch = FMath::Max(R.Pitch, Lowest);
			}
		}
		R.Roll = 0.f;
		Controller->SetControlRotation(R);
		if (bCockpit)  // the driver's eyes over the left seat
		{
			SetActorLocation(T->GetComponentTransform().TransformPosition(F->DriverEye));
			{
				static TWeakObjectPtr<AElectroDayNight> Day;  // U75: the cab's light by the sun over it
				if (!Day.IsValid())
				{
					if (TActorIterator<AElectroDayNight> It(GetWorld()); It)
					{
						Day = *It;
					}
				}
				if (Day.IsValid())
				{
					Day->CabAt(GetActorLocation(), Dt);
				}
			}
			if (GetWorld()->GetTimeSeconds() > ClusterAt)  // the instrument screen, five times a second
			{
				ClusterAt = GetWorld()->GetTimeSeconds() + .2f;
				DrawCluster(F->SocOf(DriveVi, F->Minute()), F->ChargingNow(DriveVi, F->Minute()));
				DrawNav();
			}
			if (MirrorCap[MirrorTurn])  // (the mirrors: one view back a frame, in turn; every third frame looked jerky)
			{
				MirrorCap[MirrorTurn]->CaptureScene();
			}
			MirrorTurn = (MirrorTurn + 1) % 2;
			if (SteeringWheel)  // the wheel turned twelve times the road wheels' angle, tilted towards the driver
			{
				// (-SteerShow=deg: the wheel held turned that far, for the unattended shots, U64)
				static const float SteerShow = [] { float D = 1e9f; FParse::Value(FCommandLine::Get(), TEXT("-SteerShow="), D); return D; }();
				SteeringWheel->SetRelativeRotation(FQuat(FRotator(F->SteeringTilt, 0.f, 0.f)) * FQuat(FVector::UpVector, FMath::DegreesToRadians(SteerShow < 1e8f ? SteerShow : Wheel * 9.f)));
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
	// U81.9: the walk and the look locked only while something holds them: the loading screen, the map, coming down from
	// it. Unreal counts the locks (each "lock" wants its own "unlock"): one lock too many, as when "Buraya git" was
	// pressed again on the way down, left the keys dead for good. Set afresh every frame from the state instead
	if (APlayerController* LPC = Cast<APlayerController>(Controller); LPC && !FString(FCommandLine::Get()).Contains(TEXT("-AutoShotCam=")))
	{
		const AElectroHUD* H = Hud();
		const bool bHold = ArriveT0 >= 0.f || (H && (H->IsLoading() || H->IsMapOpen()));
		LPC->ResetIgnoreMoveInput();
		LPC->ResetIgnoreLookInput();
		if (bHold)
		{
			LPC->SetIgnoreMoveInput(true);
			LPC->SetIgnoreLookInput(true);
		}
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
	static float LookUp = [] { float U = 80.f; FParse::Value(FCommandLine::Get(), TEXT("-LookUp="), U); return U; }();  // (cm over its middle)
	if (LookTruck > 0)
	{
		if (const UStaticMeshComponent* T = Fleet() ? Fleet()->TruckOf(LookTruck - 1) : nullptr)
		{
			const FVector At = T->GetComponentLocation() + FVector(0, 0, 120.f);
			SetActorLocation(At + FRotator(0.f, T->GetComponentRotation().Yaw + LookYaw, 0.f).Vector() * LookDist + FVector(0, 0, LookUp));
			if (Controller)
			{
				Controller->SetControlRotation((At - GetActorLocation()).Rotation());
			}
		}
		return;
	}
	// -KeyTest=K,S,D: key K pressed through the player's own input after S s, held D s, the pawn's place logged (a check
	// that the keys reach the walk; several: -KeyTest=W,60,3,S,66,3)
	static TArray<FString> KeyTest = [] { FString V; TArray<FString> A; if (FParse::Value(FCommandLine::Get(), TEXT("-KeyTest="), V, false)) { V.ParseIntoArray(A, TEXT(",")); } return A; }();
	if (APlayerController* KPC = Cast<APlayerController>(Controller); KPC && KeyTest.Num() >= 3)
	{
		const float Now = GetWorld()->GetTimeSeconds(), T0 = FCString::Atof(*KeyTest[1]), T1 = T0 + FCString::Atof(*KeyTest[2]);
		static bool bDown = false;
		const FKey K(*KeyTest[0]);
		if (!bDown && Now >= T0)
		{
			bDown = true;
			UE_LOG(LogTemp, Display, TEXT("KeyTest: %s down at %s, move ignored %d, walking %d"), *KeyTest[0], *GetActorLocation().ToString(), KPC->IsMoveInputIgnored(), bWalk);
			KPC->InputKey(FInputKeyEventArgs::CreateSimulated(K, IE_Pressed, 1.f));
		}
		else if (bDown && Now >= T1)
		{
			bDown = false;
			KPC->InputKey(FInputKeyEventArgs::CreateSimulated(K, IE_Released, 0.f));
			UE_LOG(LogTemp, Display, TEXT("KeyTest: %s up at %s"), *KeyTest[0], *GetActorLocation().ToString());
			KeyTest.RemoveAt(0, 3);
		}
	}
	// U81.7 (the unattended shots): -LookTram, the camera 8 m off the nearest tram's side, 2.5 m up, following it;
	// -AutoRide=S, on board the nearest tram after S s, looking along it (-AutoRideYaw= degrees more)
	static const bool bLookTram = FParse::Param(FCommandLine::Get(), TEXT("LookTram"));
	static float AutoRide = [] { float S = -1.f; FParse::Value(FCommandLine::Get(), TEXT("-AutoRide="), S); return S; }();
	if (bLookTram || (AutoRide >= 0.f && GetWorld()->GetTimeSeconds() > AutoRide))
	{
		AElectroBoats* Bo = The<AElectroBoats>(GetWorld());
		if (const UStaticMeshComponent* T = Bo ? Bo->BoatComp(Bo->TramNear(GetActorLocation(), 1.e7f)) : nullptr)
		{
			const FVector Fw = FRotator(0.f, T->GetComponentRotation().Yaw, 0.f).Vector(), Rt(-Fw.Y, Fw.X, 0.f);
			const FVector At = T->GetComponentLocation();
			if (bLookTram)
			{
				static const FVector Off = [] { FVector O(300.f, 800.f, 250.f); FParse::Value(FCommandLine::Get(), TEXT("-LookTramAhead="), O.X); FParse::Value(FCommandLine::Get(), TEXT("-LookTramSide="), O.Y); FParse::Value(FCommandLine::Get(), TEXT("-LookTramUp="), O.Z); return O; }();
				SetActorLocation(At + Rt * Off.Y + Fw * Off.X + FVector(0, 0, Off.Z));
				if (Controller)
				{
					Controller->SetControlRotation((At + FVector(0, 0, 150.f) - GetActorLocation()).Rotation());
				}
				return;
			}
			AutoRide = -1.f;
			SetActorLocation(At + Rt * 250.f + FVector(0, 0, 165.f));
			bWalk = true;
			Ride();
			float Extra = 0.f;
			FParse::Value(FCommandLine::Get(), TEXT("-AutoRideYaw="), Extra);
			if (Controller)
			{
				Controller->SetControlRotation(FRotator(-6.f, T->GetComponentRotation().Yaw + Extra, 0.f));
			}
			UE_LOG(LogTemp, Display, TEXT("AutoRide: on the tram %d at %s"), RideBoat, *GetActorLocation().ToString());
		}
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
	if (RideBoat >= 0)  // U81.7 on the tram: carried with it; the walking keys move along its aisle
	{
		const AElectroBoats* Bo = The<AElectroBoats>(GetWorld());
		const UStaticMeshComponent* T = Bo ? Bo->BoatComp(RideBoat) : nullptr;
		if (!T)
		{
			RideBoat = -1;
			return;
		}
		const FTransform X = T->GetComponentTransform();
		const float Yaw = X.Rotator().Yaw;
		if (FMath::Abs(FMath::FindDeltaAngleDegrees(RideYaw, Yaw)) > 90.f)  // turned round at the end of the line (the car is
		{                                                                   // the same both ways): one stays where one is
			RideLocal.X = -RideLocal.X;
			RideLocal.Y = -RideLocal.Y;
		}
		RideYaw = Yaw;
		const FVector Step = X.InverseTransformVector(GetActorLocation() - RideSet);  // this frame's walking
		RideLocal.X = FMath::Clamp(RideLocal.X + Step.X, -TramAisleX, TramAisleX);
		RideLocal.Y = FMath::Clamp(RideLocal.Y + Step.Y, -TramAisleY, TramAisleY);
		RideSet = X.TransformPosition(RideLocal);
		SetActorLocation(RideSet);
		LastGood = RideSet;
		return;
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
		if (const AElectroBoats* Bo = The<AElectroBoats>(GetWorld()))  // U81: and out of the tram
		{
			TArray<FElectroBody> Trams;
			Bo->TramBodies(Feet, 3000.f, Trams);
			for (const FElectroBody& Bd : Trams)
			{
				const FVector Rs(-Bd.Fwd.Y, Bd.Fwd.X, 0.f);
				const FVector G = Feet - Bd.Mid;
				const float A = FVector::DotProduct(G, Bd.Fwd), B = FVector::DotProduct(G, Rs);
				const float Ia = Bd.HalfLen + 35.f - FMath::Abs(A), Ib = Bd.HalfW + 35.f - FMath::Abs(B);
				if (Ia > 0.f && Ib > 0.f && FMath::Abs(G.Z) < 300.f)
				{
					Push += Ia < Ib ? Bd.Fwd * FMath::Sign(A) * Ia : Rs * FMath::Sign(B) * Ib;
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
