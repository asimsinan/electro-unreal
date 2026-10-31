#include "ElectroHUD.h"
#include "CanvasItem.h"
#include "ContentStreaming.h"
#include "DistanceFieldAtlas.h"
#include "MeshCardBuild.h"
#include "ShaderCompiler.h"
#include "ElectroStreet.h"
#include "EngineUtils.h"
#include "Dom/JsonObject.h"
#include "Engine/Canvas.h"
#include "Engine/Texture2D.h"
#include "RenderUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

void AElectroHUD::BeginPlay()
{
	Super::BeginPlay();
	Map = LoadObject<UTexture2D>(nullptr, TEXT("/Game/Map/T_Map.T_Map"));
	Loading = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/T_Loading.T_Loading"));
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

void AElectroHUD::DrawFullMap()
{
	if (!Map)
	{
		return;
	}
	const APlayerController* PC = GetOwningPlayerController();
	float MX = 0.f, MY = 0.f;
	if (PC && PC->GetMousePosition(MX, MY) && bDrag)  // panning: the map follows the mouse
	{
		const float Scale = Canvas->ClipY * MapZoom / Span;
		const FVector2D Delta = FVector2D(MX, MY) - DragMouse;
		bMoved |= Delta.Size() > 4.f;
		Centre = DragCentre - Delta / Scale;
	}
	DrawRect(FLinearColor(.18f, .2f, .22f, 1.f), 0.f, 0.f, Canvas->ClipX, Canvas->ClipY);
	const FVector2D A = ToScreen(FVector2D(X0, Y0)), B = ToScreen(FVector2D(X0 + Span, Y0 + Span));
	// only the part on screen, so the texture's edge is not stretched
	const float SX0 = FMath::Max(A.X, 0.f), SY0 = FMath::Max(A.Y, 0.f), SX1 = FMath::Min(B.X, Canvas->ClipX), SY1 = FMath::Min(B.Y, Canvas->ClipY);
	if (SX1 > SX0 && SY1 > SY0)
	{
		const float Inv = 1.f / (B.X - A.X);
		DrawTexture(Map, SX0, SY0, SX1 - SX0, SY1 - SY0, (SX0 - A.X) * Inv, (SY0 - A.Y) * Inv, (SX1 - SX0) * Inv, (SY1 - SY0) * Inv, FLinearColor::White, BLEND_Opaque);
	}
	if (const APawn* P = GetOwningPawn())
	{
		const FVector L = P->GetActorLocation();
		DrawArrow(ToScreen(FVector2D(L.X, L.Y)), PC ? PC->GetControlRotation().Yaw : 0.f, 14.f);
	}
	DrawRect(FLinearColor(0.f, 0.f, 0.f, .6f), 0.f, 0.f, Canvas->ClipX, 34.f);
	DrawText(TEXT("İSTANBUL   ·   M: kapat   ·   tekerlek: yakınlaş   ·   sürükle: kaydır   ·   tıkla: oraya uç"), FLinearColor::White, 20.f, 8.f, nullptr, 1.2f);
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
		TEXT("M: harita; haritada bir yere tıkla, oraya uç"),
		TEXT("V: kuşbakışı  ·  tekerlek: hız"),
		TEXT("N: gece ya da gündüz  ·  P: zaman aksın"),
		TEXT("H: bütün tuşlar ve kaynaklar"),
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
	if (bLoading && DrawLoading())
	{
		return;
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
}

void AElectroHUD::DrawHelp()
{
	static const TCHAR* Lines[] = {
		TEXT("ELECTRO · İstanbul"),
		TEXT(""),
		TEXT("Fare: bak   ·   W A S D: ilerle   ·   E / Q: yüksel, alçal"),
		TEXT("Tekerlek veya + / -: hız   ·   Shift: hızlı (yürürken koş)"),
		TEXT("F: yürü / uç   ·   C: arkadan / gözden   ·   V: kuşbakışı   ·   M: harita (tıkla: oraya uç)"),
		TEXT("N: gece / gündüz   ·   T / G: saat ileri / geri   ·   P: zaman aksın   ·   [ ]: fare hassasiyeti"),
		TEXT(""),
		TEXT("Kaynaklar"),
		TEXT("Şehir, yollar, binalar, tramvay hattı: © OpenStreetMap katkıcıları (ODbL 1.0)"),
		TEXT("Arazi: AWS Terrain Tiles (SRTM, GMTED ve diğerleri)"),
		TEXT("\"Galata Kulesi\": Bar0nline, Sketchfab (CC BY 4.0)"),
		TEXT("\"Maiden's Tower, Istanbul (night lit)\": Dimiter, Sketchfab (CC BY 4.0)"),
		TEXT("Yayalar: Quaternius (CC0)   ·   Dokular: ambientCG (CC0)   ·   Yazı: Roboto (Apache 2.0)"),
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
	bMap = !bMap;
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
	MapZoom = FMath::Clamp(MapZoom * FMath::Pow(1.25f, Steps), .8f, 40.f);
}

void AElectroHUD::Press()
{
	APlayerController* PC = GetOwningPlayerController();
	float MX, MY;
	if (bMap && PC && PC->GetMousePosition(MX, MY))
	{
		bDrag = true;
		bMoved = false;
		DragMouse = FVector2D(MX, MY);
		DragCentre = Centre;
	}
}

void AElectroHUD::Release()
{
	APlayerController* PC = GetOwningPlayerController();
	if (bMap && bDrag && !bMoved && PC && Canvas)  // a click: fly there, 200 m up, looking ahead and down
	{
		const FVector2D W = ToWorld(DragMouse);
		if (APawn* P = PC->GetPawn())
		{
			P->SetActorLocation(FVector(W.X, W.Y, 20000.f));
			PC->SetControlRotation(FRotator(-30.f, PC->GetControlRotation().Yaw, 0.f));
		}
		bDrag = false;
		ToggleMap();
		return;
	}
	bDrag = false;
}
