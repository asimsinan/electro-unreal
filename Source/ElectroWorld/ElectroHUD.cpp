#include "ElectroHUD.h"
#include "Engine/GameViewportClient.h"
#include "Widgets/SWindow.h"
#include "HAL/PlatformApplicationMisc.h"
#include "UnrealClient.h"
#include "HAL/IConsoleManager.h"
#include "GlobalRenderResources.h"
#include "CanvasItem.h"
#include "ElectroFleet.h"
#include "ElectroGameMode.h"
#include "ContentStreaming.h"
#include "DistanceFieldAtlas.h"
#include "MeshCardBuild.h"
#include "ShaderCompiler.h"
#include "ElectroStreet.h"
#include "ElectroWorld.h"
#include "EngineUtils.h"
#include "Dom/JsonObject.h"
#include "Engine/Canvas.h"
#include "Engine/Texture2D.h"
#include "RenderUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Brushes/SlateColorBrush.h"
#include "Framework/Application/SlateApplication.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"

void AElectroHUD::BeginPlay()
{
	Super::BeginPlay();
	Map = LoadObject<UTexture2D>(nullptr, TEXT("/Game/Map/T_Map.T_Map"));
	Loading = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/T_Loading.T_Loading"));
	SoundDelivered = LoadObject<USoundBase>(nullptr, TEXT("/Game/UI/Sounds/S_delivered.S_delivered"));
	IconCharger = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Icons/T_icon_charger.T_icon_charger"));
	IconCustomer = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Icons/T_icon_customer.T_icon_customer"));
	IconServing = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Icons/T_icon_serving.T_icon_serving"));
	IconDelivered = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Icons/T_icon_delivered.T_icon_delivered"));
	IconDepot = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Icons/T_icon_depot.T_icon_depot"));
	IconVan = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Icons/T_icon_van.T_icon_van"));
	MissionTitle = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Icons/T_mission_passed.T_mission_passed"));
	bLoading = !FString(FCommandLine::Get()).Contains(TEXT("-AutoShot=")) || FParse::Param(FCommandLine::Get(), TEXT("AutoShotLoading"));  // the unattended shots go straight in
	if (APlayerController* PC = GetOwningPlayerController())
	{
		PC->ConsoleCommand(TEXT("DisableAllScreenMessages"));  // the engine's "Preparing ..." lines: the loading screen says it
		PC->SetIgnoreMoveInput(bLoading);
		PC->SetIgnoreLookInput(bLoading);
	}
	FString Text;
	TSharedPtr<FJsonObject> J;
	if (FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("Data/map.json"))) &&
		FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) && J.IsValid())
	{
		X0 = J->GetNumberField(TEXT("x0"));
		Y0 = J->GetNumberField(TEXT("y0"));
		Span = J->GetNumberField(TEXT("span"));
	}
}

void AElectroHUD::DrawArrow(const FVector2D& At, float Yaw, float Size)
{
	// the camera's place and heading: a white arrowhead with a dark rim (screen y down, as the map's south)
	const FVector2D F(FMath::Cos(FMath::DegreesToRadians(Yaw)), FMath::Sin(FMath::DegreesToRadians(Yaw)));
	const FVector2D R(-F.Y, F.X);
	for (const auto& [Scale, Colour] : {TPair<float, FLinearColor>(1.35f, FLinearColor(0.f, 0.f, 0.f, .8f)), TPair<float, FLinearColor>(1.f, FLinearColor(1.f, .85f, .2f, 1.f))})
	{
		const float S = Size * Scale;
		FCanvasTriangleItem Tri(At + F * S, At - F * S * .75f + R * S * .55f, At - F * S * .3f, GWhiteTexture);
		Tri.SetColor(Colour);
		Canvas->DrawItem(Tri);
		FCanvasTriangleItem Tri2(At + F * S, At - F * S * .3f, At - F * S * .75f - R * S * .55f, GWhiteTexture);
		Tri2.SetColor(Colour);
		Canvas->DrawItem(Tri2);
	}
}

void AElectroHUD::DrawMinimap()
{
	const APawn* P = GetOwningPawn();
	if (!P || !Map)
	{
		return;
	}
	const float Side = FMath::RoundToFloat(Canvas->ClipY * .26f);
	const FVector2D Origin(Canvas->ClipX * .02f, Canvas->ClipY * .98f - Side);
	const FVector L = P->GetActorLocation();
	const float Width = FMath::Clamp(70000.f + FMath::Max(L.Z - 10000.f, 0.f) * 1.6f, 70000.f, 800000.f);  // cm across: 700 m low, wider up high
	const float U = (L.X - Width / 2 - X0) / Span, V = (L.Y - Width / 2 - Y0) / Span, UL = Width / Span;
	DrawRect(FLinearColor(0.f, 0.f, 0.f, .7f), Origin.X - 4.f, Origin.Y - 4.f, Side + 8.f, Side + 8.f);
	DrawTexture(Map, Origin.X, Origin.Y, Side, Side, U, V, UL, UL, FLinearColor::White, BLEND_Opaque);
	const FVector2D Corner(L.X - Width / 2, L.Y - Width / 2);
	DrawFleetOnMap([&](const FVector2D& W) { return Origin + (W - Corner) / Width * Side; }, FBox2D(Origin, Origin + FVector2D(Side, Side)), 4.f);
	const APlayerController* PC = GetOwningPlayerController();
	DrawArrow(Origin + FVector2D(Side, Side) * .5f, PC ? PC->GetControlRotation().Yaw : 0.f, Side * .05f);
	DrawText(TEXT("K"), FLinearColor::White, Origin.X + Side * .5f - 5.f, Origin.Y + 4.f, nullptr, 1.1f);  // north (Kuzey)
	DrawRect(FLinearColor(0.f, 0.f, 0.f, .65f), Origin.X, Origin.Y + Side - 22.f, Side, 22.f);  // under the scale's text
	DrawText(FString::Printf(TEXT("%.0f m  ·  M: harita  ·  V: kuşbakışı"), Width / 100.f), FLinearColor::White, Origin.X + 6.f, Origin.Y + Side - 19.f, nullptr, 1.f);
}

FVector2D AElectroHUD::ToScreen(const FVector2D& W) const
{
	const float Scale = Canvas->ClipY * MapZoom / Span;  // px a cm: the whole map's height at zoom 1
	return FVector2D(Canvas->ClipX, Canvas->ClipY) * .5f + (W - Centre) * Scale;
}

FVector2D AElectroHUD::ToWorld(const FVector2D& S) const
{
	const float Scale = Canvas->ClipY * MapZoom / Span;
	return Centre + (S - FVector2D(Canvas->ClipX, Canvas->ClipY) * .5f) / Scale;
}

void AElectroHUD::DrawFullMap(float Alpha)
{
	if (!Map)
	{
		return;
	}
	const APlayerController* PC = GetOwningPlayerController();
	if (GoAt >= 0.f)  // going: the map zooms in on the place, then hands over
	{
		const float T = FMath::Clamp((GetWorld()->GetRealTimeSeconds() - GoAt) / 1.1f, 0.f, 1.f);
		const float E = FMath::InterpEaseInOut(0.f, 1.f, T, 2.f);
		const FVector2D To = bPinWalk ? FVector2D(PinStreet.X, PinStreet.Y) : PinW;
		Centre = FMath::Lerp(GoCentre0, To, E);
		MapZoom = FMath::Exp(FMath::Lerp(FMath::Loge(GoZoom0), FMath::Loge(40.f), E));
		if (T >= 1.f)
		{
			Arrive();
			return;
		}
	}
	float MX = 0.f, MY = 0.f;
	if (PC && PC->GetMousePosition(MX, MY) && bDrag)  // panning: the map follows the mouse
	{
		MX /= UiK;
		MY /= UiK;
		const float Scale = Canvas->ClipY * MapZoom / Span;
		const FVector2D Delta = FVector2D(MX, MY) - DragMouse;
		bMoved |= Delta.Size() > 10.f;  // (a click on a trackpad moves a few pixels: not a drag)
		Centre = DragCentre - Delta / Scale;
	}
	DrawRect(FLinearColor(.18f, .2f, .22f, Alpha), 0.f, 0.f, Canvas->ClipX, Canvas->ClipY);
	const FVector2D A = ToScreen(FVector2D(X0, Y0)), B = ToScreen(FVector2D(X0 + Span, Y0 + Span));
	// only the part on screen, so the texture's edge is not stretched
	const float SX0 = FMath::Max(A.X, 0.f), SY0 = FMath::Max(A.Y, 0.f), SX1 = FMath::Min(B.X, Canvas->ClipX), SY1 = FMath::Min(B.Y, Canvas->ClipY);
	if (SX1 > SX0 && SY1 > SY0)
	{
		const float Inv = 1.f / (B.X - A.X);
		DrawTexture(Map, SX0, SY0, SX1 - SX0, SY1 - SY0, (SX0 - A.X) * Inv, (SY0 - A.Y) * Inv, (SX1 - SX0) * Inv, (SY1 - SY0) * Inv,
			FLinearColor(1.f, 1.f, 1.f, Alpha), Alpha < 1.f ? BLEND_Translucent : BLEND_Opaque);
	}
	if (Alpha < 1.f)  // fading over the 3D world: the map and the pin alone
	{
		DrawPin(Alpha);
		return;
	}
	if (bClick && GoAt < 0.f)  // a click kept since the last frame: the card's buttons (as drawn then), else a new pin
	{
		TakeClick();
	}
	if (const APawn* P = GetOwningPawn())
	{
		DrawFleetOnMap([&](const FVector2D& W) { return ToScreen(W); }, FBox2D(FVector2D(0, 34), FVector2D(Canvas->ClipX, Canvas->ClipY)), 7.f);
		const FVector L = P->GetActorLocation();
		DrawArrow(ToScreen(FVector2D(L.X, L.Y)), PC ? PC->GetControlRotation().Yaw : 0.f, 14.f);
	}
	DrawPin(1.f);
	if (GoAt < 0.f)
	{
		DrawPinCard();
	}
	DrawRect(FLinearColor(0.f, 0.f, 0.f, .6f), 0.f, 0.f, Canvas->ClipX, 34.f);
	DrawText(TEXT("İSTANBUL   ·   M: kapat   ·   tekerlek: yakınlaş   ·   sürükle: kaydır   ·   tıkla: yer seç, sonra Buraya git"), FLinearColor::White, 20.f, 8.f, nullptr, 1.2f);
}

void AElectroHUD::DrawPin(float Alpha)
{
	if (!bPin)
	{
		return;
	}
	const FVector2D At = ToScreen(PinW);
	if (bPinWalk && FVector2D::Distance(PinW, FVector2D(PinStreet.X, PinStreet.Y)) > 1500.f)  // the street it lands on, and a dotted line to it
	{
		const FVector2D S = ToScreen(FVector2D(PinStreet.X, PinStreet.Y));
		const int32 N = FMath::Max(2, FMath::FloorToInt(FVector2D::Distance(At, S) / 9.f));
		for (int32 i = 0; i <= N; i += 2)
		{
			Disc(FMath::Lerp(At, S, float(i) / N), 1.8f, FLinearColor(1.f, 1.f, 1.f, .8f * Alpha));
		}
		Disc(S, 6.f, FLinearColor(1.f, 1.f, 1.f, Alpha));
		Disc(S, 4.f, FLinearColor(.2f, .55f, 1.f, Alpha));
	}
	// a map pin: its head over the place, its point on it
	const FVector2D Head = At - FVector2D(0.f, 20.f);
	FCanvasTriangleItem Tip(At, Head + FVector2D(-8.f, 4.f), Head + FVector2D(8.f, 4.f), GWhiteTexture);
	Tip.SetColor(FLinearColor(.86f, .16f, .14f, Alpha));
	Canvas->DrawItem(Tip);
	Disc(Head, 11.f, FLinearColor(1.f, 1.f, 1.f, Alpha));
	Disc(Head, 9.f, FLinearColor(.86f, .16f, .14f, Alpha));
	Disc(Head, 3.5f, FLinearColor(1.f, 1.f, 1.f, Alpha));
}

void AElectroHUD::DrawPinCard()
{
	GoButton = CancelButton = FBox2D(ForceInit);
	if (!bPin)
	{
		return;
	}
	// where it is (degrees, as make_map.py's projection: x east, y south of 28.95 E, 41.05 N), how far, how one gets there
	const double KY = 6371000.0 * PI / 180.0, KX = KY * FMath::Cos(FMath::DegreesToRadians(41.05));
	const double Lon = 28.95 + PinW.X / 100.0 / KX, Lat = 41.05 - PinW.Y / 100.0 / KY;
	auto Comma = [](const FString& S) { return S.Replace(TEXT("."), TEXT(",")); };
	const FString Where = Comma(FString::Printf(TEXT("%.4f° K   %.4f° D"), Lat, Lon));
	FString Far;
	if (const APawn* P = GetOwningPawn())
	{
		const float M = FVector2D::Distance(FVector2D(P->GetActorLocation().X, P->GetActorLocation().Y), PinW) / 100.f;
		Far = M < 1000.f ? FString::Printf(TEXT("Buradan %.0f m"), M) : Comma(FString::Printf(TEXT("Buradan %.1f km"), M / 1000.f));
	}
	const float StreetM = FVector2D::Distance(PinW, FVector2D(PinStreet.X, PinStreet.Y)) / 100.f;
	const FString How = !bPinWalk ? FString(TEXT("Ayrıntılı şehrin dışı: havadan"))
		: StreetM > 15.f ? FString::Printf(TEXT("Yürüyerek  ·  en yakın sokak %.0f m"), StreetM) : FString(TEXT("Yürüyerek, sokakta"));
	const float W = 300.f, H = 150.f;
	const FVector2D At = ToScreen(PinW);
	float X = At.X + 24.f, Y = At.Y - H * .5f - 10.f;
	if (X + W > Canvas->ClipX - 12.f)  // no room on the right: on the left of the pin
	{
		X = At.X - 24.f - W;
	}
	Y = FMath::Clamp(Y, 46.f, Canvas->ClipY - H - 12.f);
	DrawRect(FLinearColor(0.f, 0.f, 0.f, .35f), X + 4.f, Y + 5.f, W, H);  // its shadow
	DrawRect(FLinearColor(.07f, .08f, .1f, .94f), X, Y, W, H);
	DrawRect(FLinearColor(.86f, .16f, .14f, 1.f), X, Y, 4.f, H);  // the pin's red down the edge
	// (U78: from the search, its name and what it is instead of "Seçilen yer" and the degrees)
	const FString Title = PinName.IsEmpty() ? FString(TEXT("Seçilen yer")) : PinName.Len() > 30 ? PinName.Left(29) + TEXT("…") : PinName;
	const FString Sub = PinSub.IsEmpty() ? Where : PinSub.Len() > 42 ? PinSub.Left(41) + TEXT("…") : PinSub;
	DrawText(Title, FLinearColor(1.f, .85f, .3f), X + 18.f, Y + 12.f, nullptr, 1.3f);
	DrawText(Sub, FLinearColor(.7f, .74f, .8f), X + 18.f, Y + 38.f, nullptr, 1.f);
	DrawText(Far, FLinearColor::White, X + 18.f, Y + 58.f, nullptr, 1.05f);
	DrawText(How, bPinWalk ? FLinearColor(.6f, .85f, 1.f) : FLinearColor(1.f, .7f, .5f), X + 18.f, Y + 78.f, nullptr, 1.f);
	float MX = -1.f, MY = -1.f;
	if (const APlayerController* PC = GetOwningPlayerController())
	{
		PC->GetMousePosition(MX, MY);
		MX /= UiK;
		MY /= UiK;
	}
	auto Button = [&](const FString& Label, float BX, float BW, bool bMain, FBox2D& Box)
	{
		const float BY = Y + H - 44.f, BH = 32.f;
		Box = FBox2D(FVector2D(BX, BY), FVector2D(BX + BW, BY + BH));
		const bool bOver = Box.IsInside(FVector2D(MX, MY));
		if (bMain)
		{
			DrawRect(bOver ? FLinearColor(1.f, .9f, .4f) : FLinearColor(1.f, .8f, .2f), BX, BY, BW, BH);
		}
		else
		{
			DrawRect(FLinearColor(1.f, 1.f, 1.f, bOver ? .22f : .1f), BX, BY, BW, BH);
		}
		float TW, TH;
		GetTextSize(Label, TW, TH, nullptr, 1.15f);
		DrawText(Label, bMain ? FLinearColor(.08f, .08f, .08f) : FLinearColor::White, BX + (BW - TW) * .5f, BY + (BH - TH) * .5f, nullptr, 1.15f);
	};
	Button(TEXT("Buraya git"), X + 18.f, 160.f, true, GoButton);
	Button(TEXT("İptal"), X + 188.f, 94.f, false, CancelButton);
}

void AElectroHUD::Arrive()
{
	// the 3D camera straight down over the place at the height that shows what the map showed: the map's visible
	// height (Span / MapZoom) in the camera's vertical field of view
	GoAt = -1.f;
	const APlayerController* PC = GetOwningPlayerController();
	const float Fov = PC && PC->PlayerCameraManager ? PC->PlayerCameraManager->GetFOVAngle() : 90.f;
	const float HalfV = FMath::Atan(FMath::Tan(FMath::DegreesToRadians(Fov * .5f)) * Canvas->ClipY / Canvas->ClipX);
	const float Height = Span / MapZoom * .5f / FMath::Tan(HalfV);
	const FVector2D Keep = Centre;
	const float KeepZoom = MapZoom;
	const bool bWasPin = bPin;
	ToggleMap();  // closed: the controls back, the pin cleared
	Centre = Keep;  // (the fade draws the map as it was handed over)
	MapZoom = KeepZoom;
	bPin = bWasPin;
	FadeAt = GetWorld()->GetRealTimeSeconds();
	if (AElectroFlyPawn* P = Cast<AElectroFlyPawn>(GetOwningPawn()))
	{
		P->ArriveAt(bPinWalk ? PinStreet : FVector(PinW.X, PinW.Y, 20000.f), Height, bPinWalk, bPinWalk ? PinYaw : -90.f);
	}
}

int32 AElectroHUD::Pending(FString& What) const
{
	// what the world still waits for, the largest first named
	const int32 Tex = IStreamingManager::Get().GetNumWantingResources();
	int32 Shaders = 0, Fields = 0, Cards = 0;
#if WITH_EDITOR
	Shaders = GShaderCompilingManager ? GShaderCompilingManager->GetNumRemainingJobs() : 0;
	Fields = GDistanceFieldAsyncQueue ? GDistanceFieldAsyncQueue->GetNumOutstandingTasks() : 0;
	Cards = GCardRepresentationAsyncQueue ? GCardRepresentationAsyncQueue->GetNumOutstandingTasks() : 0;
#endif
	if (Shaders > 0)
	{
		What = FString::Printf(TEXT("Gölgelendiriciler derleniyor (%d)"), Shaders);
	}
	else if (Fields + Cards > 0)
	{
		What = FString::Printf(TEXT("Işık için şehir hazırlanıyor (%d)"), Fields + Cards);
	}
	else if (Tex > 0)
	{
		What = FString::Printf(TEXT("Dokular yükleniyor (%d)"), Tex);
	}
	else
	{
		What = TEXT("Hazır");
	}
	return Tex + Shaders + Fields + Cards;
}

bool AElectroHUD::DrawLoading()
{
	const float Now = GetWorld()->GetRealTimeSeconds();
	FString What;
	const int32 Left = Pending(What);
	MostPending = FMath::Max(MostPending, Left);
	if (LoadedAt < 0.f && ((Left == 0 && Now > 4.f) || Now > 90.f))  // ready (or waited long enough): fade out over 1.2 s
	{
		LoadedAt = Now;
		UE_LOG(LogElectro, Display, TEXT("Loading: done at %.0f s (%s, %d left); walking and looking from now"), Now, *What, Left);
	}
	const float Alpha = LoadedAt < 0.f ? 1.f : 1.f - (Now - LoadedAt) / 1.2f;
	if (Alpha <= 0.f)
	{
		bLoading = false;
		if (APlayerController* PC = GetOwningPlayerController())
		{
			PC->SetIgnoreMoveInput(false);
			PC->SetIgnoreLookInput(false);
		}
		return false;
	}
	const float W = Canvas->ClipX, H = Canvas->ClipY;
	DrawRect(FLinearColor(.02f, .03f, .05f, Alpha), 0.f, 0.f, W, H);
	if (Loading)  // the picture filling the screen, cropped to its shape, slowly drawing nearer
	{
		const float Img = float(Loading->GetSizeX()) / FMath::Max(1, Loading->GetSizeY()), Scr = W / H;
		const float Zoom = 1.f + FMath::Min(Now, 90.f) * .0015f;
		float UL = 1.f / Zoom, VL = 1.f / Zoom;
		(Img > Scr ? UL : VL) *= Img > Scr ? Scr / Img : Img / Scr;
		DrawTexture(Loading, 0.f, 0.f, W, H, (1.f - UL) * .5f, (1.f - VL) * .5f, UL, VL, FLinearColor(1.f, 1.f, 1.f, Alpha), BLEND_Translucent);
	}
	for (int32 i = 0; i < 48; ++i)  // a dark band rising from the bottom, for the text (whole pixels: no seams)
	{
		const float Top = FMath::FloorToFloat(H * (.5f + .5f * i / 48.f)), Next = FMath::FloorToFloat(H * (.5f + .5f * (i + 1) / 48.f));
		DrawRect(FLinearColor(0.f, 0.f, 0.f, Alpha * .9f * FMath::Pow(i / 47.f, 1.4f)), 0.f, Top, W, Next - Top);
	}
	const float Lx = W * .06f, Base = H * .74f;
	DrawText(TEXT("ELECTRO"), FLinearColor(1.f, .82f, .35f, Alpha), Lx, Base, nullptr, 3.2f);
	float EW, EH;
	GetTextSize(TEXT("ELECTRO"), EW, EH, nullptr, 3.2f);
	DrawText(TEXT("İstanbul"), FLinearColor(1.f, 1.f, 1.f, Alpha), Lx + EW + 18.f, Base + 9.f, nullptr, 2.4f);
	DrawText(TEXT("Elektrikli araç filolarının şehri  ·  OpenStreetMap'ten kurulmuş, gezilebilir İstanbul"), FLinearColor(1.f, 1.f, 1.f, .8f * Alpha), Lx, Base + 58.f, nullptr, 1.2f);
	const float BarW = W - 2.f * Lx, BarY = Base + 104.f;
	const float Done = LoadedAt >= 0.f ? 1.f : FMath::Clamp(.15f + .85f * (1.f - float(Left) / MostPending), 0.f, .97f);
	DrawRect(FLinearColor(1.f, 1.f, 1.f, .18f * Alpha), Lx, BarY, BarW, 4.f);
	DrawRect(FLinearColor(1.f, .82f, .35f, Alpha), Lx, BarY, BarW * Done, 4.f);
	DrawText(What, FLinearColor(1.f, 1.f, 1.f, .75f * Alpha), Lx, BarY + 14.f, nullptr, 1.05f);
	static const TCHAR* Tips[] = {
		TEXT("F: yürü ya da uç  ·  C: arkadan ya da gözden bak"),
		TEXT("M: harita; bir yere tıkla, Buraya git: oraya inersin"),
		TEXT("V: kuşbakışı  ·  tekerlek: hız"),
		TEXT("N: gece ya da gündüz  ·  P: zaman aksın"),
		TEXT("H: bütün tuşlar ve kaynaklar"),
		TEXT("Tab: ELECTRO kamyonlarını izle  ·  K: kamyonu sür"),
		TEXT("İstiklal'de tramvayın yanında E: bin"),
	};
	const FString Tip = Tips[int32(Now / 4.f) % UE_ARRAY_COUNT(Tips)];
	float TW, TH;
	GetTextSize(Tip, TW, TH, nullptr, 1.05f);
	DrawText(Tip, FLinearColor(1.f, 1.f, 1.f, .75f * Alpha), Lx + BarW - TW, BarY + 14.f, nullptr, 1.05f);
	return true;
}

void AElectroHUD::DrawHUD()
{
	Super::DrawHUD();
	// U69: on a Retina screen the game window at its full pixels: its size asked in points doubled once (the window as
	// big on the screen as before), the 3D drawn at half of that and brought up by TSR (r.ScreenPercentage 50, its history
	// at the output's size): as costly as before (about 30 frames a second in the cab), the edges at the screen's own
	// pixels. Before, the game drew 1280 x 720 and the screen stretched it twice over: every edge in steps ("pürüz")
	static bool bRetina = false;
	if (!bRetina && !GIsEditor && GEngine && GEngine->GameViewport)
	{
		const float K = FPlatformApplicationMisc::IsHighDPIModeEnabled() ? FPlatformApplicationMisc::GetDPIScaleFactorAtPoint(0.f, 0.f) : 1.f;
		if (K > 1.01f)
		{
			bRetina = true;
			FVector2D VS;
			GEngine->GameViewport->GetViewportSize(VS);
			if (!GEngine->GameViewport->IsFullScreenViewport() && VS.X > 0.f)
			{
				FSystemResolution::RequestResolutionChange(FMath::RoundToInt(VS.X * K), FMath::RoundToInt(VS.Y * K), EWindowMode::Windowed);
			}
			for (const auto& [Name, Value] : {TPair<const TCHAR*, float>(TEXT("r.ScreenPercentage"), 50.f), TPair<const TCHAR*, float>(TEXT("r.TSR.History.ScreenPercentage"), 100.f)})
			{
				if (IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(Name))
				{
					V->Set(Value, ECVF_SetByCode);
				}
			}
			UE_LOG(LogElectro, Display, TEXT("Retina: backing scale %.1f, the window %.0f x %.0f px -> %.0f x %.0f px, 3D at 50 %%"), K, VS.X, VS.Y, VS.X * K, VS.Y * K);
		}
	}
	// (the canvas's scale: the same backing scale)

	// U69: laid out in points on a Retina screen: the canvas scaled by the backing scale, its size in points
	UiK = FPlatformApplicationMisc::IsHighDPIModeEnabled() ? FMath::Max(1.f, FPlatformApplicationMisc::GetDPIScaleFactorAtPoint(0.f, 0.f)) : 1.f;
	const float CX = Canvas->ClipX, CY = Canvas->ClipY;
	const bool bScaled = UiK > 1.01f && Canvas->Canvas;
	if (bScaled)
	{
		Canvas->ClipX = CX / UiK;
		Canvas->ClipY = CY / UiK;
		Canvas->Canvas->PushRelativeTransform(FScaleMatrix(FVector(UiK, UiK, 1.f)));
	}
	DrawHUDPoints();
	if (bScaled)
	{
		Canvas->Canvas->PopTransform();
		Canvas->ClipX = CX;
		Canvas->ClipY = CY;
	}
}

void AElectroHUD::DrawHUDPoints()
{
	if (bLoading && DrawLoading())
	{
		return;
	}
	if (PendingPick >= 0)  // U78: a search result picked (in Slate's handler last frame)
	{
		const int32 Hit = PendingPick;
		PendingPick = -1;
		DoPick(Hit);
	}
	if (bSearchClose)
	{
		bSearchClose = false;
		CloseSearch();
	}
	// -AutoShotSearch="text,t[,pick]" (U78): at t s the map opens and the search with the text typed; with pick, 2 s
	// later its first result is taken
	static FString SearchArg = [] { FString S; FParse::Value(FCommandLine::Get(), TEXT("-AutoShotSearch="), S, false); return S; }();
	static int32 SearchStage = 0;
	if (!SearchArg.IsEmpty() && SearchStage < 2 && GetOwningPawn())
	{
		TArray<FString> V;
		SearchArg.ParseIntoArray(V, TEXT(","));
		const float Now = GetWorld()->GetTimeSeconds();
		if (V.Num() >= 2 && SearchStage == 0 && Now >= FCString::Atof(*V[1]))
		{
			if (!bMap)
			{
				ToggleMap();
			}
			OpenSearch();
			SearchType(V[0]);
			SearchStage = V.Num() >= 3 ? 1 : 2;
		}
		else if (SearchStage == 1 && Now >= FCString::Atof(*V[1]) + 2.f)
		{
			PendingPick = 0;
			SearchStage = 2;
		}
	}
	static bool bHelpAsked = FParse::Param(FCommandLine::Get(), TEXT("AutoShotHelp"));  // -AutoShotHelp: the keys and credits, for checking
	if (bHelpAsked)
	{
		bHelpAsked = false;
		bHelp = true;
	}
	static bool bAsked = FParse::Param(FCommandLine::Get(), TEXT("AutoShotMap"));  // -AutoShotMap: open the map, for checking
	if (bAsked && GetOwningPawn() && GetWorld()->GetTimeSeconds() > 3.f)
	{
		bAsked = false;
		ToggleMap();
	}
	// -AutoShotGo="lon,lat,t": at t s the map opens with a pin there and its card, 2 s later "Buraya git" (for checking
	// the hand-over in the unattended shots)
	static FString GoArg = [] { FString S; FParse::Value(FCommandLine::Get(), TEXT("-AutoShotGo="), S, false); return S; }();
	static int32 GoStage = 0;
	if (!GoArg.IsEmpty() && GoStage < 2)
	{
		TArray<FString> V;
		GoArg.ParseIntoArray(V, TEXT(","));
		const float Now = GetWorld()->GetTimeSeconds();
		if (V.Num() == 3 && GoStage == 0 && Now >= FCString::Atof(*V[2]))
		{
			const double KY = 6371000.0 * PI / 180.0, KX = KY * FMath::Cos(FMath::DegreesToRadians(41.05));
			if (!bMap)
			{
				ToggleMap();
			}
			PinW = FVector2D((FCString::Atod(*V[0]) - 28.95) * KX * 100.0, (41.05 - FCString::Atod(*V[1])) * KY * 100.0);
			Centre = FMath::Lerp(Centre, PinW, .6f);
			MapZoom = 6.f;
			bPin = true;
			const AElectroFlyPawn* P = Cast<AElectroFlyPawn>(GetOwningPawn());
			bPinWalk = P && P->StreetNear(PinW, PinStreet, &PinYaw);
			GoStage = 1;
		}
		else if (GoStage == 1 && Now >= FCString::Atof(*V[2]) + 2.f)
		{
			GoAt = GetWorld()->GetRealTimeSeconds();
			GoCentre0 = Centre;
			GoZoom0 = MapZoom;
			GoStage = 2;
		}
	}
	// -AutoShotClick=t (U60): at t s the map opens and the screen's middle is clicked as the mouse would (press, release:
	// the click kept, taken while drawing), 2 s later the card's "Buraya git" the same way
	static float ClickT = [] { float T = -1.f; FParse::Value(FCommandLine::Get(), TEXT("-AutoShotClick="), T); return T; }();
	static int32 ClickStage = 0;
	if (ClickT >= 0.f && ClickStage < 2 && GetOwningPawn())
	{
		const float Now = GetWorld()->GetTimeSeconds();
		if (ClickStage == 0 && Now >= ClickT)
		{
			if (!bMap)
			{
				ToggleMap();
			}
			bDrag = true;
			bMoved = false;
			DragMouse = FVector2D(Canvas->ClipX, Canvas->ClipY) * .5f;
			Release();
			ClickStage = 1;
		}
		else if (ClickStage == 1 && Now >= ClickT + 2.f && GoButton.bIsValid)
		{
			bDrag = true;
			bMoved = false;
			DragMouse = GoButton.GetCenter();
			Release();
			ClickStage = 2;
		}
	}
	if (!bMap)
	{
		DrawFleetWorld();
	}
	if (!bCockpit)  // (U62.24: not from the seat, "araç içindeyken sol üst ev durumları da görüş açısını kapatıyor")
	{
		DrawFleetPanel();
	}
	if (Kmh >= 0.f && !bMap)  // driving: the gauge, lower right; the round's next stop over it
	{
		if (!bCockpit)  // (U62: from the seat the cab's own instrument screen shows the speed)
		{
			DrawGauge();
		}
		DrawDriving();
	}
	if (TActorIterator<AElectroDayNight> It(GetWorld()); It)  // the clock, upper right
	{
		const int32 H = FMath::FloorToInt(It->Hour), Min = FMath::FloorToInt((It->Hour - H) * 60.f);
		const FString T = FString::Printf(TEXT("%02d:%02d%s"), H, Min, It->IsRunning() ? TEXT("  ▶") : TEXT(""));
		DrawRect(FLinearColor(0.f, 0.f, 0.f, .55f), Canvas->ClipX - 150.f, 16.f, 134.f, 34.f);
		DrawText(T, FLinearColor::White, Canvas->ClipX - 140.f, 20.f, nullptr, 1.6f);
	}
	if (bMap)
	{
		DrawFullMap();
	}
	else if (FadeAt >= 0.f)  // the map fading out over the 3D world that took over from it
	{
		const float T = (GetWorld()->GetRealTimeSeconds() - FadeAt) / .8f;
		if (T < 1.f)
		{
			DrawFullMap(1.f - T * T * (3.f - 2.f * T));
		}
		else
		{
			FadeAt = -1.f;
			bPin = false;
		}
	}
	else
	{
		DrawMinimap();
	}
	if (!Note.IsEmpty() && GetWorld()->GetTimeSeconds() < NoteUntil)  // the note, centred above
	{
		float W, H;
		GetTextSize(Note, W, H, nullptr, 1.4f);
		DrawRect(FLinearColor(0.f, 0.f, 0.f, .6f), (Canvas->ClipX - W) * .5f - 14.f, 60.f, W + 28.f, H + 14.f);
		DrawText(Note, FLinearColor::White, (Canvas->ClipX - W) * .5f, 67.f, nullptr, 1.4f);
	}
	const FString Osm = TEXT("© OpenStreetMap katkıcıları  ·  H: tuşlar ve kaynaklar");
	float OW, OH;
	GetTextSize(Osm, OW, OH, nullptr, 1.f);
	DrawText(Osm, FLinearColor(1.f, 1.f, 1.f, .8f), Canvas->ClipX - OW - 14.f, Canvas->ClipY - OH - 10.f, nullptr, 1.f);
	if (bHelp)
	{
		DrawHelp();
	}
	DrawMissionDone();
}

void AElectroHUD::DrawMissionDone()
{
	// as a driving game's "mission passed": a dark band across the upper middle, the title in gold (make_ui_images.py),
	// the mission's name, a thin rule, the day's figures each with its value and a tick, a rule, the completion with a
	// gold coin; the keys in a box, lower right
	const AElectroFleet* F = Fleet();
	if (!F || !F->IsDone())
	{
		DoneAt = -1.f;
		return;
	}
	const float Now = GetWorld()->GetRealTimeSeconds();
	if (DoneAt < 0.f)
	{
		DoneAt = Now;
	}
	const float T = Now - DoneAt, A = FMath::Clamp(T / .5f, 0.f, 1.f), Grow = 1.f + .3f * (1.f - FMath::Clamp(T / .35f, 0.f, 1.f));
	const float W = Canvas->ClipX, H = Canvas->ClipY, Cx = W * .5f;
	const float Top = H * .13f, Bottom = H * .52f;
	for (int32 y = FMath::FloorToInt(Top); y < FMath::FloorToInt(Bottom); y += 2)  // the band, its edges soft
	{
		const float U = (y - Top) / (Bottom - Top), Edge = FMath::Min(U, 1.f - U);
		DrawRect(FLinearColor(0.f, 0.f, 0.f, A * .55f * FMath::Min(1.f, Edge * 12.f)), 0.f, float(y), W, 2.f);
	}
	float Y = Top + 8.f;
	if (MissionTitle)
	{
		const float TW = W * .46f * Grow, TH = TW * MissionTitle->GetSizeY() / FMath::Max(1, MissionTitle->GetSizeX());
		DrawTexture(MissionTitle, Cx - TW * .5f, Y - (Grow - 1.f) * TH * .5f, TW, TH, 0.f, 0.f, 1.f, 1.f, FLinearColor(1.f, 1.f, 1.f, A), BLEND_Translucent);
		Y += W * .46f * MissionTitle->GetSizeY() / FMath::Max(1, MissionTitle->GetSizeX()) - 6.f;
	}
	float TW, TH;
	auto Middle = [&](const FString& S, float Scale, const FLinearColor& Col)
	{
		GetTextSize(S, TW, TH, nullptr, Scale);
		DrawText(S, Col, Cx - TW * .5f, Y, nullptr, Scale);
		Y += TH + 6.f;
	};
	Middle(TEXT("İstanbul Teslimat Günü"), 1.5f, FLinearColor(1.f, 1.f, 1.f, A));
	const float Half = FMath::Min(W * .2f, 300.f);
	auto Rule = [&]() { DrawRect(FLinearColor(1.f, 1.f, 1.f, A * .7f), Cx - Half, Y + 4.f, 2.f * Half, 1.5f); Y += 14.f; };
	auto Tick = [&](float X, float Yc)  // a white box with a tick in it
	{
		DrawRect(FLinearColor(1.f, 1.f, 1.f, A), X, Yc - 7.f, 14.f, 14.f);
		DrawLine(X + 3.f, Yc, X + 6.f, Yc + 4.f, FLinearColor(0.f, 0.f, 0.f, A), 2.f);
		DrawLine(X + 6.f, Yc + 4.f, X + 12.f, Yc - 4.f, FLinearColor(0.f, 0.f, 0.f, A), 2.f);
	};
	auto Line = [&](const FString& Label, const FString& Value)
	{
		GetTextSize(Label, TW, TH, nullptr, 1.15f);
		DrawText(Label, FLinearColor(1.f, 1.f, 1.f, A), Cx - Half + 8.f, Y, nullptr, 1.15f);
		GetTextSize(Value, TW, TH, nullptr, 1.15f);
		DrawText(Value, FLinearColor(1.f, 1.f, 1.f, A), Cx + Half - 30.f - TW, Y, nullptr, 1.15f);
		Tick(Cx + Half - 20.f, Y + TH * .5f);
		Y += TH + 6.f;
	};
	Rule();
	auto Comma = [](float V) { return FString::Printf(TEXT("%.1f"), V).Replace(TEXT("."), TEXT(",")); };
	const float Start = F->FirstDeparture(), Mins = F->Minute() - Start;
	Line(TEXT("Görev süresi"), FString::Printf(TEXT("%s – %s  (%d sa %02d dk)"), *F->Clock(Start), *F->Clock(F->Minute()), FMath::FloorToInt(Mins / 60.f), FMath::FloorToInt(FMath::Fmod(Mins, 60.f))));
	Line(TEXT("Teslimat"), FString::Printf(TEXT("%d / %d"), F->Served(F->Minute()), F->CustomerCount()));
	Line(TEXT("Mesafe"), FString::Printf(TEXT("%s km  ·  %d araç"), *Comma(F->TotalKm()), F->Vehicles().Num()));
	Line(TEXT("Enerji"), FString::Printf(TEXT("%s kWh  ·  %d şarj, %s kWh"), *Comma(F->TotalKm() * F->ConsumptionKwhKm()), F->ChargeStops(), *Comma(F->Recharged())));
	Rule();
	const int32 Pct = F->CustomerCount() > 0 ? FMath::RoundToInt(100.f * F->Served(F->Minute()) / F->CustomerCount()) : 0;
	const FString Done = FString::Printf(TEXT("Tamamlama   %%%d"), Pct);
	GetTextSize(Done, TW, TH, nullptr, 1.35f);
	DrawText(Done, FLinearColor(1.f, 1.f, 1.f, A), Cx - TW * .5f - 12.f, Y, nullptr, 1.35f);
	Disc(FVector2D(Cx + TW * .5f + 4.f, Y + TH * .5f), 10.f, FLinearColor(.92f, .72f, .2f, A));  // the gold coin
	Disc(FVector2D(Cx + TW * .5f + 4.f, Y + TH * .5f), 6.f, FLinearColor(.75f, .55f, .1f, A));
	const FString Keys = TEXT("Yeniden oyna  R     Çık  Esc Esc");  // the keys, lower right
	GetTextSize(Keys, TW, TH, nullptr, 1.05f);
	DrawRect(FLinearColor(0.f, 0.f, 0.f, A * .75f), W - TW - 44.f, H - TH - 46.f, TW + 24.f, TH + 12.f);
	DrawText(Keys, FLinearColor(1.f, 1.f, 1.f, A), W - TW - 32.f, H - TH - 40.f, nullptr, 1.05f);
}

void AElectroHUD::DrawHelp()
{
	static const TCHAR* Lines[] = {
		TEXT("ELECTRO · İstanbul"),
		TEXT(""),
		TEXT("Fare: bak   ·   W A S D: ilerle   ·   E / Q: yüksel, alçal   ·   yürürken tramvayın yanında E: bin / in"),
		TEXT("Tekerlek veya + / -: hız   ·   Shift: hızlı (yürürken koş)"),
		TEXT("F: yürü / uç   ·   C: arkadan / gözden   ·   B: önden bak   ·   V: kuşbakışı   ·   M: harita (tıkla, sonra Buraya git; S: yer ara)"),
		TEXT("N: gece / gündüz   ·   T / G: saat ileri / geri   ·   P: zaman aksın   ·   [ ]: fare hassasiyeti   ·   Esc iki kez: çık"),
		TEXT("ELECTRO filosu: Boşluk oynat / durdur   ·   , . hız   ·   Tab: kamyonu izle   ·   K: kamyonu sür   ·   R: gün baştan"),
		TEXT(""),
		TEXT("Kaynaklar"),
		TEXT("Şehir, yollar, binalar, tramvay hattı: © OpenStreetMap katkıcıları (ODbL 1.0)"),
		TEXT("Arazi: AWS Terrain Tiles (SRTM, GMTED ve diğerleri)"),
		TEXT("Galata Kulesi: proje sahibinin modeli (o yoksa \"Galata Kulesi\": Bar0nline, Sketchfab, CC BY 4.0)"),
		TEXT("Kız Kulesi: proje sahibinin modeli (o yoksa \"Maiden's Tower, Istanbul (night lit)\": Dimiter, Sketchfab, CC BY 4.0)"),
		TEXT("Tramvay zili: Andy Mabbett, \"Sydney tram 18 - 2016-02-14-2.ogg\", Wikimedia Commons, CC BY-SA 4.0 (kırpıldı, süzüldü)"),
		TEXT("Oyuncunun bedeni: MetaHuman (Epic Games)   ·   Yayalar: Quaternius (CC0)"),
		TEXT("Dokular: ambientCG (CC0)   ·   Yazı: Roboto (Apache 2.0)"),
		TEXT("Bank, çöp kutusu, saksı, rögar kapakları, grafiti: Quixel Megascans (Fab)"),
		TEXT("Kat dağılımı: İBB Açık Veri, Mahalle Bazlı Bina Sayıları 2017 (İBB Açık Veri Lisansı)"),
		TEXT("Şarj istasyonları: Open Charge Map   ·   Müşteriler ve talepler sentetik (gözlenmiş teslimat değil)"),
		TEXT("Unreal Engine ile yapıldı. Araçlar, tekneler, camiler, köprü, sesler: ELECTRO projesi"),
		TEXT(""),
		TEXT("H: kapat"),
	};
	const float W = 900.f, LH = 26.f, Hgt = LH * UE_ARRAY_COUNT(Lines) + 40.f;
	const float X = (Canvas->ClipX - W) * .5f, Y = (Canvas->ClipY - Hgt) * .5f;
	DrawRect(FLinearColor(0.f, 0.f, 0.f, .78f), X, Y, W, Hgt);
	for (int32 i = 0; i < UE_ARRAY_COUNT(Lines); ++i)
	{
		const bool bHead = i == 0 || FString(Lines[i]) == TEXT("Kaynaklar");
		DrawText(Lines[i], bHead ? FLinearColor(1.f, .85f, .3f) : FLinearColor::White, X + 24.f, Y + 20.f + i * LH, nullptr, bHead ? 1.3f : 1.05f);
	}
}

void AElectroHUD::ToggleMap()
{
	if (SearchRoot.IsValid())
	{
		CloseSearch();
	}
	bMap = !bMap;
	bPin = bClick = false;
	GoAt = FadeAt = -1.f;
	APlayerController* PC = GetOwningPlayerController();
	if (bMap)
	{
		if (const APawn* P = GetOwningPawn())
		{
			Centre = FVector2D(P->GetActorLocation().X, P->GetActorLocation().Y);
		}
		MapZoom = 4.f;  // about 4 km tall round the camera
	}
	if (PC)
	{
		PC->SetShowMouseCursor(bMap);
		PC->SetIgnoreLookInput(bMap);
		PC->SetIgnoreMoveInput(bMap);
		if (bMap)
		{
			FInputModeGameAndUI Mode;
			Mode.SetHideCursorDuringCapture(false);
			PC->SetInputMode(Mode);
		}
		else
		{
			PC->SetInputMode(FInputModeGameOnly());
		}
	}
	bDrag = false;
}

void AElectroHUD::Zoom(float Steps)
{
	if (GoAt >= 0.f)  // going: the zoom is the animation's
	{
		return;
	}
	MapZoom = FMath::Clamp(MapZoom * FMath::Pow(1.25f, Steps), .8f, 40.f);
}

void AElectroHUD::Press()
{
	APlayerController* PC = GetOwningPlayerController();
	float MX, MY;
	if (bMap && GoAt < 0.f && PC && PC->GetMousePosition(MX, MY))
	{
		bDrag = true;
		bMoved = false;
		DragMouse = FVector2D(MX, MY) / UiK;
		DragCentre = Centre;
	}
}

void AElectroHUD::Release()
{
	// (the HUD's Canvas is only there while it draws: the click is kept and taken in DrawFullMap; before U60 it was
	// taken here, Canvas null, and no click ever set a pin)
	if (bMap && bDrag && !bMoved)
	{
		bClick = true;
	}
	bDrag = false;
}

void AElectroHUD::TakeClick()
{
	bClick = false;
	if (bPin && GoButton.bIsValid && GoButton.IsInside(DragMouse))  // Buraya git: zoom in on it
	{
		UE_LOG(LogElectro, Display, TEXT("Map: Buraya git"));
		GoAt = GetWorld()->GetRealTimeSeconds();
		GoCentre0 = Centre;
		GoZoom0 = MapZoom;
		return;
	}
	if (bPin && CancelButton.bIsValid && CancelButton.IsInside(DragMouse))
	{
		bPin = false;
		return;
	}
	PinW = ToWorld(DragMouse);
	bPin = true;
	PinName.Empty();
	PinSub.Empty();
	const APlayerController* PC = GetOwningPlayerController();
	const AElectroFlyPawn* P = PC ? Cast<AElectroFlyPawn>(PC->GetPawn()) : nullptr;
	bPinWalk = P && P->StreetNear(PinW, PinStreet, &PinYaw);
	UE_LOG(LogElectro, Display, TEXT("Map: pin at X=%.0f Y=%.0f (%s)"), PinW.X, PinW.Y, bPinWalk ? TEXT("a street near: on foot") : TEXT("by air"));
}

AElectroFleet* AElectroHUD::Fleet() const
{
	TActorIterator<AElectroFleet> It(GetWorld());
	return It ? *It : nullptr;
}

void AElectroHUD::DrawFleetPanel()
{
	AElectroFleet* F = Fleet();
	if (!F || F->Vehicles().Num() == 0)
	{
		return;
	}
	const float M = F->Minute(), X = 16.f, W = 380.f, Row = 26.f;
	const int32 N = F->Vehicles().Num();
	const float H = 76.f + Row * N + 26.f;
	DrawRect(FLinearColor(0.f, 0.f, 0.f, .58f), X, 16.f, W, H);
	const FString Status = F->IsDone() ? FString(TEXT("✓ rotalama bitti, R: baştan"))
		: FString::Printf(TEXT("%s ×%d%s"), F->IsPlaying() ? TEXT("▶") : TEXT("❚❚"), FMath::RoundToInt(F->Rate * 60.f), F->Rate * 60.f < 1.5f ? TEXT(" gerçek zaman") : TEXT(""));
	DrawText(FString::Printf(TEXT("ELECTRO filo  ·  %s  ·  %s"), *F->Clock(M), *Status), FLinearColor(1.f, .85f, .35f),
		X + 12.f, 24.f, nullptr, 1.25f);
	DrawText(FString::Printf(TEXT("Teslim edilen müşteri: %d / %d"), F->Served(M), F->CustomerCount()), FLinearColor::White, X + 12.f, 50.f, nullptr, 1.05f);
	for (int32 vi = 0; vi < N; ++vi)
	{
		const AElectroFleet::FVehicle& V = F->Vehicles()[vi];
		const AElectroFleet::FState St = F->StateOf(vi, M - V.Lag);
		const float Y = 78.f + Row * vi;
		// the battery as the van has it (the driven one's own, the cab's screen the same); charging: green, a bolt, a
		// note when it starts
		const bool bCh = F->ChargingNow(vi, M);
		if (WasCharging.Num() != N)
		{
			WasCharging.Init(false, N);
		}
		if (bCh && !WasCharging[vi])
		{
			Toast(FString::Printf(TEXT("%s şarj oluyor  ·  %.0f kW"), *V.Id, F->ChargerKw()), 4.f);
		}
		WasCharging[vi] = bCh;
		const bool bMine = Kmh >= 0.f && F->IsDriven(vi);
		DrawRect(V.Colour, X + 12.f, Y + 4.f, 12.f, 12.f);
		DrawText(V.Id, FLinearColor::White, X + 32.f, Y, nullptr, 1.05f);
		if (bCh && IconCharger)  // charging: the green bolt before the word
		{
			DrawTexture(IconCharger, X + 96.f, Y + 1.f, 18.f, 18.f, 0.f, 0.f, 1.f, 1.f, FLinearColor::White, BLEND_Translucent);
		}
		const FString What = bCh ? FString(TEXT("     şarjda")) : bMine ? FString(TEXT("sende")) : V.bUnder ? FString(TEXT("tünelde")) : St.Status;
		DrawText(What, bCh ? FLinearColor(.3f, 1.f, .5f) : FLinearColor(1.f, 1.f, 1.f, .85f), X + 100.f, Y, nullptr, 1.05f);
		const float Pct = FMath::Clamp(F->SocOf(vi, M) / FMath::Max(F->Battery(), 1.f), 0.f, 1.f);  // the battery
		DrawRect(FLinearColor(1.f, 1.f, 1.f, .2f), X + 210.f, Y + 6.f, 110.f, 8.f);
		const float Pulse = bCh ? .75f + .25f * FMath::Sin(GetWorld()->GetRealTimeSeconds() * 6.f) : 1.f;
		DrawRect((Pct > .3f || bCh ? FLinearColor(.2f, .85f, .4f) : FLinearColor(.95f, .35f, .2f)) * Pulse, X + 210.f, Y + 6.f, 110.f * Pct, 8.f);
		DrawText(FString::Printf(TEXT("%%%.0f"), FMath::FloorToFloat(Pct * 100.f)), FLinearColor::White, X + 326.f, Y, nullptr, 1.f);
	}
	DrawText(TEXT("Boşluk: oynat/durdur  ·  , .: hız  ·  Tab: izle  ·  K: sür"), FLinearColor(1.f, 1.f, 1.f, .7f), X + 12.f, 78.f + Row * N + 2.f, nullptr, .95f);
}

void AElectroHUD::DrawFleetWorld()
{
	AElectroFleet* F = Fleet();
	APlayerController* PC = GetOwningPlayerController();
	if (!F || !PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Cam = PC->PlayerCameraManager->GetCameraLocation();
	const float M = F->Minute();
	// the pins in sight only (not through the buildings): a line from the camera, 16 nodes a frame in turn
	const int32 NN = F->Nodes().Num();
	if (PinSeen.Num() != NN)
	{
		PinSeen.Init(1, NN);
	}
	FCollisionQueryParams Q(TEXT("ElectroPins"), true, PC->GetPawn());
	int32 Ni = -1;
	auto Pin = [&](const FVector& At, const FLinearColor& Fill, float MaxDist, const TCHAR* Sign, float Px)
	{
		const float D = FVector::Dist(At, Cam);
		FVector2D S;
		if (D > MaxDist || !PC->ProjectWorldLocationToScreen(At, S, true))
		{
			return;
		}
		S /= UiK;
		if (NN > 0 && (Ni - PinNext + NN) % NN < 16)
		{
			FHitResult Hit;
			PinSeen[Ni] = !GetWorld()->LineTraceSingleByChannel(Hit, Cam, At, ECC_Visibility, Q) || Hit.Distance > D - 300.f;
		}
		if (!PinSeen[Ni])
		{
			return;
		}
		const float R = FMath::Clamp(Px * 3000.f / FMath::Max(D, 1.f), Px * .45f, Px);  // nearer, bigger
		Disc(S, R + 2.f, FLinearColor(1.f, 1.f, 1.f, .85f));  // a round pin with a white rim
		Disc(S, R, FLinearColor(Fill.R, Fill.G, Fill.B, .92f));
		if (Sign && FCString::Strcmp(Sign, TEXT("BOLT")) == 0 && IconCharger)  // a charger's: the bolt (the font has no ⚡)
		{
			DrawTexture(IconCharger, S.X - R - 2.f, S.Y - R - 2.f, 2.f * R + 4.f, 2.f * R + 4.f, 0.f, 0.f, 1.f, 1.f, FLinearColor::White, BLEND_Translucent);
		}
		else if (Sign && R > 7.f)
		{
			float TW, TH;
			GetTextSize(Sign, TW, TH, nullptr, R / 9.f);
			DrawText(Sign, FLinearColor::White, S.X - TW * .5f, S.Y - TH * .5f, nullptr, R / 9.f);
		}
	};
	for (const TPair<FString, AElectroFleet::FNode>& NP : F->Nodes())  // depot, stations, customers at the kerb, 3 m up
	{
		if (F->HasMarkers())  // (the fleet's 3D pins stand there instead)
		{
			break;
		}
		const AElectroFleet::FNode& N = NP.Value;
		++Ni;
		const FVector At = N.Kerb + FVector(0, 0, 300.f);
		if (N.Kind == 'd')
		{
			Pin(At, FLinearColor(.1f, .1f, .12f), 1500000.f, TEXT("D"), 16.f);
		}
		else if (N.Kind == 's')
		{
			Pin(At, F->IsCharging(N.Id, M) ? FLinearColor(.1f, .75f, .3f) : FLinearColor(.95f, .7f, .05f), 600000.f, TEXT("BOLT"), 12.f);
		}
		else
		{
			const TCHAR C = F->CustomerState(N.Id, M);
			Pin(At, C == 'd' ? FLinearColor(.15f, .7f, .35f) : C == 's' ? FLinearColor(.95f, .5f, .1f) : FLinearColor(.2f, .4f, .9f), 400000.f,
				C == 'd' ? TEXT("✓") : nullptr, 10.f);
		}
	}
	PinNext = NN > 0 ? (PinNext + 16) % NN : 0;
	for (const AElectroFleet::FVehicle& V : F->Vehicles())  // the vehicles' names over them: a small dark tag, a dot in the
	{                                                          // van's colour; not close by (the van itself is in sight) nor far
		const int32 Vi = int32(&V - F->Vehicles().GetData());
		const bool bCh = F->ChargingNow(Vi, F->Minute());
		const FVector Top = V.Comp ? V.Comp->GetComponentLocation() : V.Pos;
		const float D = FVector::Dist(Top, Cam);
		FVector2D S;
		if ((D < 2500.f && !bCh) || D > 400000.f || !PC->ProjectWorldLocationToScreen(Top + FVector(0, 0, 420.f), S, true))
		{
			continue;
		}
		S /= UiK;
		const FString T = bCh ? FString::Printf(TEXT("%s · şarjda %%%.0f"), *V.Id, FMath::FloorToFloat(F->SocOf(Vi, F->Minute()) / FMath::Max(F->Battery(), 1.f) * 100.f))
			: V.bUnder ? V.Id + TEXT(" · tünelde") : V.Id;
		const float Sz = FMath::Clamp(30000.f / D, .75f, .95f);
		float TW, TH;
		GetTextSize(T, TW, TH, nullptr, Sz);
		const float H = TH + 6.f, W = TW + H + 10.f, X = S.X - W * .5f, Y = S.Y - H;
		const FLinearColor Back(0.f, 0.f, 0.f, .5f);
		Disc(FVector2D(X + H * .5f, Y + H * .5f), H * .5f, Back);  // a pill: two half discs and a band
		Disc(FVector2D(X + W - H * .5f, Y + H * .5f), H * .5f, Back);
		DrawRect(Back, X + H * .5f, Y, W - H, H);
		Disc(FVector2D(X + H * .5f, Y + H * .5f), H * .28f, FLinearColor(V.Colour.R, V.Colour.G, V.Colour.B, 1.f));
		DrawText(T, bCh ? FLinearColor(.4f, 1.f, .55f) : FLinearColor(1.f, 1.f, 1.f, .92f), X + H + 2.f, Y + 3.f, nullptr, Sz);
	}
}

void AElectroHUD::DrawFleetOnMap(TFunctionRef<FVector2D(const FVector2D&)> ToMap, const FBox2D& Clip, float Dot)
{
	AElectroFleet* F = Fleet();
	if (!F)
	{
		return;
	}
	const float M = F->Minute();
	auto Inside = [&](const FVector2D& P) { return P.X >= Clip.Min.X && P.Y >= Clip.Min.Y && P.X <= Clip.Max.X && P.Y <= Clip.Max.Y; };
	for (const AElectroFleet::FVehicle& V : F->Vehicles())  // the routes
	{
		for (int32 i = 1; i < V.MapLine.Num(); ++i)
		{
			const FVector2D A = ToMap(V.MapLine[i - 1]), B = ToMap(V.MapLine[i]);
			if (Inside(A) && Inside(B))
			{
				DrawLine(A.X, A.Y, B.X, B.Y, V.Colour, Dot * .5f);
			}
		}
	}
	for (const TPair<FString, AElectroFleet::FNode>& NP : F->Nodes())
	{
		const AElectroFleet::FNode& N = NP.Value;
		const FVector2D P = ToMap(FVector2D(N.Kerb));
		if (!Inside(P))
		{
			continue;
		}
		// icons (make_ui_images.py): a charger a green disc with a bolt, a delivery point a pin (blue waiting, orange
		// being served, green with a tick delivered) standing on its place, the depot a warehouse
		const TCHAR C = N.Kind == 'c' ? F->CustomerState(N.Id, M) : 'x';
		UTexture2D* Icon = N.Kind == 'd' ? IconDepot.Get() : N.Kind == 's' ? IconCharger.Get() : C == 'd' ? IconDelivered.Get() : C == 's' ? IconServing.Get() : IconCustomer.Get();
		const float Sz = N.Kind == 'd' ? Dot * 5.f : N.Kind == 's' ? Dot * 3.6f : Dot * 3.4f;
		if (Icon)
		{
			const float Up = N.Kind == 'c' ? Sz * .45f : 0.f;  // (a pin's tip on the place)
			DrawTexture(Icon, P.X - Sz * .5f, P.Y - Sz * .5f - Up, Sz, Sz, 0.f, 0.f, 1.f, 1.f, FLinearColor::White, BLEND_Translucent);
		}
		else
		{
			DrawRect(FLinearColor::White, P.X - Dot * .5f, P.Y - Dot * .5f, Dot, Dot);
		}
	}
	for (const AElectroFleet::FVehicle& V : F->Vehicles())  // the vehicles: a van from above in their colour, on a dark disc, heading their way
	{
		const FVector P3 = V.Comp ? V.Comp->GetComponentLocation() : V.Pos;
		const float Yaw = V.Comp ? V.Comp->GetComponentRotation().Yaw : V.Yaw;
		const FVector2D P = ToMap(FVector2D(P3));
		if (!Inside(P))
		{
			continue;
		}
		const float Sz = Dot * 5.f;
		Disc(P, Sz * .52f, FLinearColor(0.f, 0.f, 0.f, .55f));
		Disc(P, Sz * .46f, FLinearColor(V.Colour.R, V.Colour.G, V.Colour.B, 1.f));
		if (IconVan)
		{
			// the map's x along the world's x, its y along the world's y: the icon (drawn pointing up) turned to the heading
			const FVector2D Ahead = ToMap(FVector2D(P3) + FVector2D(FMath::Cos(FMath::DegreesToRadians(Yaw)), FMath::Sin(FMath::DegreesToRadians(Yaw))) * 1000.f) - P;
			FCanvasTileItem It(P - FVector2D(Sz, Sz) * .4f, IconVan->GetResource(), FVector2D(Sz, Sz) * .8f, FLinearColor::White);
			It.BlendMode = SE_BLEND_Translucent;
			It.Rotation = FRotator(0.f, FMath::RadiansToDegrees(FMath::Atan2(Ahead.Y, Ahead.X)) + 90.f, 0.f);
			It.PivotPoint = FVector2D(.5f, .5f);
			Canvas->DrawItem(It);
		}
	}
}

void AElectroHUD::Delivered(const FString& Title, const FString& Sub)
{
	BannerTitle = Title;
	BannerSub = Sub;
	BannerAt = GetWorld()->GetTimeSeconds();
	if (SoundDelivered)
	{
		UGameplayStatics::PlaySound2D(this, SoundDelivered);
	}
}

void AElectroHUD::DrawDriving()
{
	AElectroFleet* F = Fleet();
	const UStaticMeshComponent* T = F ? F->TruckOf(F->DrivenIndex()) : nullptr;
	if (!T)
	{
		return;
	}
	float W, H;
	// over the gauge: where the round goes next, how far (straight), and the player's own count
	const AElectroFleet::FNode* Goal = F->DriverGoal();
	const float Dist = Goal ? FVector::Dist2D(T->GetComponentLocation(), Goal->Kerb.Z != 0.f ? Goal->Kerb : Goal->Pos) / 100.f : 0.f;
	const FString What = !Goal ? TEXT("Tur bitti") : Goal->Kind == 'c' ? FString::Printf(TEXT("Müşteri %s"), *Goal->Id) : Goal->Kind == 's' ? TEXT("Şarj durağı") : TEXT("Depo");
	const FString L1 = Goal ? FString::Printf(TEXT("Sıradaki: %s  ·  %.0f m"), *What, Dist) : What;
	const FString L2 = FString::Printf(TEXT("Senin teslimatın: %d"), F->HandedOver());
	const float BX = Canvas->ClipX - 352.f, BY = Canvas->ClipY - 318.f;
	if (!bCockpit)  // (from the seat: on the instrument screen, AElectroFlyPawn::DrawCluster)
	{
		DrawRect(FLinearColor(0.f, 0.f, 0.f, .55f), BX, BY, 330.f, 58.f);
		DrawText(L1, FLinearColor::White, BX + 12.f, BY + 7.f, nullptr, 1.15f);
		DrawText(L2, FLinearColor(.55f, .95f, .6f), BX + 12.f, BY + 32.f, nullptr, 1.f);
	}
	// at a customer: the hand-over's bar (it starts again if the van moves), or what to do to start it
	const float CX = Canvas->ClipX * .5f, BarW = 440.f, BarY = Canvas->ClipY * .74f;
	if (F->HandOver() >= 0.f)
	{
		const FString S = FString::Printf(TEXT("Teslim ediliyor  ·  kıpırdama  ·  %.0f sn"), FMath::CeilToFloat((1.f - F->HandOver()) * 5.f));
		GetTextSize(S, W, H, nullptr, 1.3f);
		DrawRect(FLinearColor(0.f, 0.f, 0.f, .6f), CX - BarW * .5f - 14.f, BarY - 40.f, BarW + 28.f, 76.f);
		DrawText(S, FLinearColor::White, CX - W * .5f, BarY - 34.f, nullptr, 1.3f);
		DrawRect(FLinearColor(1.f, 1.f, 1.f, .18f), CX - BarW * .5f, BarY + 6.f, BarW, 16.f);
		DrawRect(FLinearColor(.2f, .8f, .35f, 1.f), CX - BarW * .5f, BarY + 6.f, BarW * F->HandOver(), 16.f);
	}
	else if (Goal && Goal->Kind == 'c' && Dist < 15.f)
	{
		const FString S = TEXT("Dur ve 5 saniye bekle: teslim edilir");
		GetTextSize(S, W, H, nullptr, 1.3f);
		DrawRect(FLinearColor(0.f, 0.f, 0.f, .6f), CX - W * .5f - 14.f, BarY - 10.f, W + 28.f, H + 18.f);
		DrawText(S, FLinearColor(1.f, .85f, .3f), CX - W * .5f, BarY - 2.f, nullptr, 1.3f);
	}
	// the banner: in, 3 s, out
	const float Age = GetWorld()->GetTimeSeconds() - BannerAt;
	if (BannerAt >= 0.f && Age < 3.6f)
	{
		const float A = FMath::Clamp(Age / .2f, 0.f, 1.f) * FMath::Clamp((3.6f - Age) / .5f, 0.f, 1.f);
		const float Y = Canvas->ClipY * .2f;
		DrawRect(FLinearColor(0.f, 0.f, 0.f, .6f * A), 0.f, Y, Canvas->ClipX, 118.f);
		DrawRect(FLinearColor(.2f, .8f, .35f, A), 0.f, Y, Canvas->ClipX, 4.f);
		GetTextSize(BannerTitle, W, H, nullptr, 2.4f);
		const float IconS = 74.f, Left = CX - (W + IconS + 18.f) * .5f;
		if (IconDelivered)
		{
			DrawTexture(IconDelivered, Left, Y + 14.f, IconS, IconS, 0.f, 0.f, 1.f, 1.f, FLinearColor(1.f, 1.f, 1.f, A));
		}
		DrawText(BannerTitle, FLinearColor(.75f, 1.f, .8f, A), Left + IconS + 18.f, Y + 18.f, nullptr, 2.4f);
		DrawText(BannerSub, FLinearColor(1.f, 1.f, 1.f, .9f * A), Left + IconS + 20.f, Y + 72.f, nullptr, 1.25f);
	}
}

void AElectroHUD::DrawGauge()
{
	// a round gauge in the lower right, as a driving game's: a dark disc, the scale 0-120 km/h along 270 degrees with a
	// tick every 20, the speed's arc filled in ELECTRO's blue, the needle; the speed large in the middle, the gear and
	// the battery under it
	const float R = 92.f, CX = Canvas->ClipX - R - 34.f, CY = Canvas->ClipY - R - 52.f;
	const float Top = 120.f;
	auto At = [&](float Kph, float Rad)  // the scale: 0 at 225 degrees (lower left), Top at -45 (lower right), clockwise
	{
		const float A = FMath::DegreesToRadians(225.f - 270.f * FMath::Clamp(Kph / Top, 0.f, 1.f));
		return FVector2D(CX + FMath::Cos(A) * Rad, CY - FMath::Sin(A) * Rad);
	};
	TArray<FCanvasUVTri> Tris;
	for (int32 k = 0; k < 48; ++k)
	{
		const float A0 = 2.f * PI * k / 48.f, A1 = 2.f * PI * (k + 1) / 48.f;
		FCanvasUVTri T;
		T.V0_Pos = FVector2D(CX, CY);
		T.V1_Pos = FVector2D(CX + FMath::Cos(A0) * R, CY + FMath::Sin(A0) * R);
		T.V2_Pos = FVector2D(CX + FMath::Cos(A1) * R, CY + FMath::Sin(A1) * R);
		T.V0_Color = FLinearColor(0.02f, .03f, .05f, .78f);
		T.V1_Color = T.V2_Color = FLinearColor(0.f, 0.f, 0.f, .62f);
		Tris.Add(T);
	}
	FCanvasTriangleItem Disc(Tris, GWhiteTexture);
	Disc.BlendMode = SE_BLEND_Translucent;
	Canvas->DrawItem(Disc);
	const float Kph = FMath::Abs(Kmh);
	for (int32 k = 0; k < 60; ++k)  // the track and the filled arc
	{
		const float S0 = k * Top / 60.f, S1 = (k + 1) * Top / 60.f;
		const bool bOn = S1 <= Kph + 1.f;
		const FVector2D P0 = At(S0, R - 16.f), P1 = At(S1, R - 16.f);
		DrawLine(P0.X, P0.Y, P1.X, P1.Y, bOn ? FLinearColor(.18f, .55f, 1.f, 1.f) : FLinearColor(1.f, 1.f, 1.f, .16f), bOn ? 7.f : 4.f);
	}
	for (int32 v = 0; v <= Top; v += 20)  // ticks and their figures
	{
		const FVector2D A = At(v, R - 3.f), B = At(v, R - 8.f), L = At(v, R - 32.f);  // (outside the arc, short)
		DrawLine(A.X, A.Y, B.X, B.Y, FLinearColor(1.f, 1.f, 1.f, .8f), 2.f);
		const FString N = FString::FromInt(v);
		float W, H;
		GetTextSize(N, W, H, nullptr, .8f);
		DrawText(N, FLinearColor(1.f, 1.f, 1.f, .7f), L.X - W / 2.f, L.Y - H / 2.f, nullptr, .8f);
	}
	const FVector2D Tip = At(Kph, R - 18.f), Root = At(Kph, 20.f);  // the needle
	DrawLine(Root.X, Root.Y, Tip.X, Tip.Y, FLinearColor(1.f, .32f, .2f, 1.f), 3.f);
	const FString Big = FString::FromInt(FMath::RoundToInt(Kph));
	float W, H;
	GetTextSize(Big, W, H, nullptr, 2.6f);
	DrawText(Big, FLinearColor::White, CX - W / 2.f, CY - H * .62f, nullptr, 2.6f);
	GetTextSize(TEXT("km/sa"), W, H, nullptr, .85f);
	DrawText(TEXT("km/sa"), FLinearColor(1.f, 1.f, 1.f, .6f), CX - W / 2.f, CY + 12.f, nullptr, .85f);
	const FString G = FString::Printf(TEXT("%c"), Gear);  // the gear inside, the battery under the disc
	GetTextSize(G, W, H, nullptr, 1.2f);
	DrawText(G, Gear == 'R' ? FLinearColor(1.f, .6f, .3f) : FLinearColor(.55f, .85f, 1.f), CX - W / 2.f, CY + 30.f, nullptr, 1.2f);
	if (Charge >= 0.f)
	{
		const FString B = bCharging ? FString::Printf(TEXT("şarj oluyor  %%%d"), FMath::FloorToInt(Charge * 100.f)) : FString::Printf(TEXT("batarya %%%d  ·  menzil %s km"), FMath::FloorToInt(Charge * 100.f), *FString::Printf(TEXT("%.1f"), RangeKm).Replace(TEXT("."), TEXT(",")));
		GetTextSize(B, W, H, nullptr, .9f);
		DrawText(B, bCharging ? FLinearColor(.4f, 1.f, .55f) : Charge <= 0.f ? FLinearColor(1.f, .3f, .2f) : FLinearColor(1.f, 1.f, 1.f, .75f), CX - W / 2.f, CY + R + 6.f, nullptr, .9f);
	}
}

void AElectroHUD::Disc(const FVector2D& At, float R, const FLinearColor& C)
{
	TArray<FCanvasUVTri> Tris;
	const int32 N = FMath::Clamp(FMath::RoundToInt(R * 1.5f), 12, 40);
	for (int32 k = 0; k < N; ++k)
	{
		const float A0 = 2.f * PI * k / N, A1 = 2.f * PI * (k + 1) / N;
		FCanvasUVTri T;
		T.V0_Pos = At;
		T.V1_Pos = At + FVector2D(FMath::Cos(A0), FMath::Sin(A0)) * R;
		T.V2_Pos = At + FVector2D(FMath::Cos(A1), FMath::Sin(A1)) * R;
		T.V0_Color = T.V1_Color = T.V2_Color = C;
		Tris.Add(T);
	}
	FCanvasTriangleItem Item(Tris, GWhiteTexture);
	Item.BlendMode = SE_BLEND_Translucent;
	Canvas->DrawItem(Item);
}

// ---------------------------------------------------------------- U78: the map's search

static FString SearchFold(const FString& In)  // as make_search.py's fold: Turkish letters to plain Latin, lower case, words
{
	FString O;
	O.Reserve(In.Len());
	for (TCHAR C : In)
	{
		switch (C)
		{
		case 0x0131: case 0x0130: case 0x00EE: case 0x00CE: C = 'i'; break;  // ı İ î Î
		case 0x015F: case 0x015E: C = 's'; break;  // ş Ş
		case 0x00E7: case 0x00C7: C = 'c'; break;  // ç Ç
		case 0x011F: case 0x011E: C = 'g'; break;  // ğ Ğ
		case 0x00FC: case 0x00DC: case 0x00FB: case 0x00DB: C = 'u'; break;  // ü Ü û Û
		case 0x00F6: case 0x00D6: C = 'o'; break;  // ö Ö
		case 0x00E2: case 0x00C2: C = 'a'; break;  // â Â
		default: C = FChar::ToLower(C);
		}
		if ((C >= 'a' && C <= 'z') || (C >= '0' && C <= '9'))
		{
			O.AppendChar(C);
		}
		else if (O.Len() && O[O.Len() - 1] != ' ')
		{
			O.AppendChar(' ');
		}
	}
	O.TrimEndInline();
	return O;
}

void AElectroHUD::LoadSearch()
{
	if (SearchRows.Num())
	{
		return;
	}
	FString Text;
	TSharedPtr<FJsonObject> J;
	if (!FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("Data/search.json"))) ||
		!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J) || !J.IsValid())
	{
		UE_LOG(LogElectro, Warning, TEXT("Search: no Content/Data/search.json (Tools/make_search.py)"));
		return;
	}
	for (const TSharedPtr<FJsonValue>& K : J->GetArrayField(TEXT("kinds")))
	{
		SearchKinds.Add(K->AsString());
	}
	const TArray<TSharedPtr<FJsonValue>>& Rows = J->GetArrayField(TEXT("rows"));
	SearchRows.Reserve(Rows.Num());
	for (const TSharedPtr<FJsonValue>& V : Rows)
	{
		const TArray<TSharedPtr<FJsonValue>>& R = V->AsArray();
		if (R.Num() < 6)
		{
			continue;
		}
		FSearchRow Row;
		Row.Name = R[0]->AsString();
		Row.Kind = uint8(R[1]->AsNumber());
		Row.W = FVector2D(R[2]->AsNumber(), R[3]->AsNumber());
		Row.Sub = R[4]->AsString();
		Row.Key = R[5]->AsString();
		SearchRows.Add(MoveTemp(Row));
	}
	UE_LOG(LogElectro, Display, TEXT("Search: %d names"), SearchRows.Num());
}

void AElectroHUD::OpenSearch()
{
	if (!bMap || SearchRoot.IsValid() || GoAt >= 0.f || !GEngine || !GEngine->GameViewport)
	{
		return;
	}
	LoadSearch();
	bPin = false;
	auto Font = [](const char* Face, int32 Size) { return FCoreStyle::GetDefaultFontStyle(Face, Size); };
	TSharedRef<SVerticalBox> List = SNew(SVerticalBox);
	TSharedRef<SEditableTextBox> Box = SNew(SEditableTextBox)
		.HintText(FText::FromString(TEXT("Sokak, cadde, semt, yer ya da dükkân…")))
		.Font(Font("Regular", 17))
		.OnTextChanged_Lambda([this](const FText& T) { SearchFor(T.ToString()); })
		.OnTextCommitted_Lambda([this](const FText&, ETextCommit::Type How) { if (How == ETextCommit::OnEnter && SearchHits.Num()) { PendingPick = 0; } })
		.OnKeyDownHandler_Lambda([this](const FGeometry&, const FKeyEvent& E)
		{
			if (E.GetKey() == EKeys::Escape)
			{
				bSearchClose = true;
				return FReply::Handled();
			}
			return FReply::Unhandled();
		});
	SearchList = List;
	SearchBox = Box;
	SearchRoot = SNew(SBox).HAlign(HAlign_Center).VAlign(VAlign_Top).Padding(FMargin(0.f, 110.f, 0.f, 0.f))
	[
		SNew(SBox).WidthOverride(600.f)
		[
			SNew(SBorder).BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush")).BorderBackgroundColor(FLinearColor(.07f, .08f, .1f, .96f)).Padding(16.f)
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight()
				[
					SNew(STextBlock).Text(FText::FromString(TEXT("Haritada ara"))).Font(Font("Bold", 16)).ColorAndOpacity(FLinearColor(1.f, .85f, .3f))
				]
				+ SVerticalBox::Slot().AutoHeight().Padding(0.f, 10.f, 0.f, 8.f)[Box]
				+ SVerticalBox::Slot().AutoHeight()[List]
				+ SVerticalBox::Slot().AutoHeight().Padding(0.f, 8.f, 0.f, 0.f)
				[
					SNew(STextBlock).Text(FText::FromString(TEXT("Tıkla ya da Enter: ilk sonuç   ·   Esc: kapat"))).Font(Font("Regular", 11)).ColorAndOpacity(FLinearColor(.6f, .65f, .72f))
				]
			]
		]
	];
	GEngine->GameViewport->AddViewportWidgetContent(SearchRoot.ToSharedRef(), 50);
	if (APlayerController* PC = GetOwningPlayerController())  // (the keys to the box only: typing "m" must not close the map)
	{
		FInputModeUIOnly Mode;
		Mode.SetWidgetToFocus(Box);
		Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		PC->SetInputMode(Mode);
		PC->SetShowMouseCursor(true);
	}
	FSlateApplication::Get().SetKeyboardFocus(Box, EFocusCause::SetDirectly);
	SearchFor(TEXT(""));
}

void AElectroHUD::SearchType(const FString& Text)
{
	if (SearchBox.IsValid())
	{
		SearchBox->SetText(FText::FromString(Text));
		SearchFor(Text);
	}
}

void AElectroHUD::SearchFor(const FString& Text)
{
	SearchHits.Reset();
	const FString Q = SearchFold(Text);
	if (!Q.IsEmpty())
	{
		TArray<FString> Words;
		Q.ParseIntoArray(Words, TEXT(" "));
		const FString SpQ = TEXT(" ") + Q;
		// match: the name itself 0, its start 1, every word typed starting a word of it 2, anywhere in it 3; then the
		// kind (semt, sight, station, street, place) and how far from the map's middle
		TArray<TPair<double, int32>> Found;
		for (int32 i = 0; i < SearchRows.Num(); ++i)
		{
			const FString& K = SearchRows[i].Key;
			int32 Rank;
			if (K == Q)
			{
				Rank = 0;
			}
			else if (K.StartsWith(Q))
			{
				Rank = 1;
			}
			else
			{
				const FString SpK = TEXT(" ") + K;
				bool bAll = true;
				for (const FString& Wd : Words)
				{
					bAll = bAll && SpK.Contains(TEXT(" ") + Wd);
				}
				Rank = bAll ? 2 : K.Contains(Q) ? 3 : -1;
			}
			if (Rank >= 0)
			{
				const double D = FVector2D::Distance(SearchRows[i].W, Centre) / 100.0;  // m
				Found.Emplace(Rank * 1e9 + SearchRows[i].Kind * 1e8 + FMath::Min(D, 9e7), i);
			}
		}
		Found.Sort([](const TPair<double, int32>& A, const TPair<double, int32>& B) { return A.Key < B.Key; });
		for (const TPair<double, int32>& F : Found)  // (the same name and kind within 300 m: once)
		{
			const FSearchRow& R = SearchRows[F.Value];
			bool bDup = false;
			for (int32 h : SearchHits)
			{
				bDup = bDup || (SearchRows[h].Kind == R.Kind && SearchRows[h].Key == R.Key && FVector2D::Distance(SearchRows[h].W, R.W) < 30000.f);
			}
			if (!bDup)
			{
				SearchHits.Add(F.Value);
			}
			if (SearchHits.Num() >= 8)
			{
				break;
			}
		}
	}
	if (!SearchList.IsValid())
	{
		return;
	}
	SearchList->ClearChildren();
	static const FSlateColorBrush Plain(FLinearColor(1.f, 1.f, 1.f, .03f)), First(FLinearColor(1.f, .8f, .2f, .12f)),
		Over(FLinearColor(1.f, .8f, .2f, .28f)), Down(FLinearColor(1.f, .8f, .2f, .4f));
	static const FButtonStyle PlainStyle = FButtonStyle().SetNormal(Plain).SetHovered(Over).SetPressed(Down);
	static const FButtonStyle FirstStyle = FButtonStyle().SetNormal(First).SetHovered(Over).SetPressed(Down);
	if (!Q.IsEmpty() && SearchHits.Num() == 0)
	{
		SearchList->AddSlot().AutoHeight().Padding(4.f)
		[
			SNew(STextBlock).Text(FText::FromString(TEXT("Bulunamadı"))).Font(FCoreStyle::GetDefaultFontStyle("Regular", 13)).ColorAndOpacity(FLinearColor(.7f, .72f, .78f))
		];
	}
	for (int32 n = 0; n < SearchHits.Num(); ++n)
	{
		const FSearchRow& R = SearchRows[SearchHits[n]];
		const FString Kind = SearchKinds.IsValidIndex(R.Kind) ? SearchKinds[R.Kind] : FString();
		const FString Line2 = R.Sub.IsEmpty() ? Kind : Kind + TEXT("  ·  ") + R.Sub;
		SearchList->AddSlot().AutoHeight().Padding(0.f, 1.f)
		[
			SNew(SButton).ButtonStyle(n == 0 ? &FirstStyle : &PlainStyle).ContentPadding(FMargin(10.f, 5.f))
			.OnClicked_Lambda([this, n]() { PendingPick = n; return FReply::Handled(); })
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight()
				[
					SNew(STextBlock).Text(FText::FromString(R.Name)).Font(FCoreStyle::GetDefaultFontStyle("Bold", 14)).ColorAndOpacity(FLinearColor::White)
				]
				+ SVerticalBox::Slot().AutoHeight()
				[
					SNew(STextBlock).Text(FText::FromString(Line2)).Font(FCoreStyle::GetDefaultFontStyle("Regular", 11)).ColorAndOpacity(FLinearColor(.62f, .7f, .8f))
				]
			]
		];
	}
}

void AElectroHUD::CloseSearch()
{
	if (SearchRoot.IsValid() && GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->RemoveViewportWidgetContent(SearchRoot.ToSharedRef());
	}
	SearchRoot.Reset();
	SearchBox.Reset();
	SearchList.Reset();
	if (APlayerController* PC = GetOwningPlayerController(); PC && bMap)  // back to the map's own input
	{
		FInputModeGameAndUI Mode;
		Mode.SetHideCursorDuringCapture(false);
		PC->SetInputMode(Mode);
		PC->SetShowMouseCursor(true);
	}
}

void AElectroHUD::DoPick(int32 Hit)
{
	if (!SearchHits.IsValidIndex(Hit))
	{
		return;
	}
	const FSearchRow R = SearchRows[SearchHits[Hit]];
	CloseSearch();
	PinW = R.W;
	Centre = R.W;
	MapZoom = FMath::Clamp(R.Kind == 0 ? 10.f : 14.f, .8f, 40.f);  // (a semt: about 1.7 km of map; a street or a shop: 1.2 km, the map image still sharp)
	bPin = true;
	PinName = R.Name;
	const FString Kind = SearchKinds.IsValidIndex(R.Kind) ? SearchKinds[R.Kind] : FString();
	PinSub = R.Sub.IsEmpty() ? Kind : Kind + TEXT("  ·  ") + R.Sub;
	const APlayerController* PC = GetOwningPlayerController();
	const AElectroFlyPawn* P = PC ? Cast<AElectroFlyPawn>(PC->GetPawn()) : nullptr;
	bPinWalk = P && P->StreetNear(PinW, PinStreet, &PinYaw);
	UE_LOG(LogElectro, Display, TEXT("Search: %s (%s) at X=%.0f Y=%.0f"), *R.Name, *PinSub, PinW.X, PinW.Y);
}
