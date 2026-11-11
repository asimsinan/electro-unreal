#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "ElectroHUD.generated.h"

// The 2D map, GTA-like, from the OSM drawing of make_map.py (/Game/Map/T_Map, its corners in Content/Data/map.json):
// a minimap in the lower-left corner (north up, wider the higher the camera), and with M the full-screen map: the
// mouse wheel zooms, dragging pans, a click pins a place and "Buraya git" takes the player there (the map zooms in and hands over to the 3D camera coming down onto the player on that street). Also short notes in the middle above
// (Toast: speed, modes), H the keys and the credits (OpenStreetMap, the Sketchfab authors, the terrain, Quaternius,
// ambientCG), and OpenStreetMap's attribution always in the lower right (ODbL). At the start a loading screen (Beyoğlu
// at night, /Game/UI/T_Loading) until the world is ready: textures streamed, shaders, distance fields and Lumen's cards
// built (at most 90 s), the controls held meanwhile; then it fades.
UCLASS()
class ELECTROWORLD_API AElectroHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void BeginPlay() override;
	virtual void DrawHUD() override;
	// U69: on a Retina screen the game draws at its full pixels (bAllowHighDPIInGameMode); the HUD is laid out in points,
	// its canvas scaled by UiK (the screen's backing scale), the mouse and projected points divided by it
	float UiK = 1.f;
	void DrawHUDPoints();

	bool IsMapOpen() const { return bMap; }
	void ToggleMap();
	// U78: the map's search (S with the map open): a box in the middle; as one types, the best 8 of the city's streets,
	// semts, sights, stations and shops (Content/Data/search.json, make_search.py); one picked, the map zooms there and
	// pins it with its name, its card's "Buraya git" as for a click. Esc closes it
	void OpenSearch();
	bool IsSearchOpen() const { return SearchRoot.IsValid(); }
	void SearchType(const FString& Text);  // (the unattended shots: as if typed)
	void SearchPickFirst() { PendingPick = 0; }
	void Zoom(float Steps);
	void Press();
	void Release();
	void Toast(const FString& Text, float Seconds = 2.5f) { Note = Text; NoteUntil = GetWorld()->GetTimeSeconds() + Seconds; }
	void ToggleHelp() { bHelp = !bHelp; }
	// the player handed something over (AElectroFleet::UpdateDriver): a banner across the upper screen and a chime
	void Delivered(const FString& Title, const FString& Sub);
	bool bCockpit = false;  // driving from the seat: the next stop is on the cab's instrument screen, not over the gauge (U62)
	bool IsLoading() const { return bLoading; }
	UTexture2D* MapTexture(float& OutX0, float& OutY0, float& OutSpan) const { OutX0 = X0; OutY0 = Y0; OutSpan = Span; return Map; }  // the city map and its place (cm)  // the loading screen still covers the world
	// driving: the van's speed (km/h, -1: not driving), its gear ('D', 'R', 'P') and battery (0-1): the gauge, lower right
	float Kmh = -1.f;
	TCHAR Gear = 'P';
	float Charge = -1.f;
	float RangeKm = 0.f;  // how far the charge left still takes it (the plan's kWh a km)
	bool bCharging = false;  // the driven van at a charger, charging

private:
	// "Buraya git": a click on the map pins the place and opens a card beside it (where it is, how far, on foot or
	// from the air) with "Buraya git" and "İptal"; going, the map zooms in on the place (1.1 s), then hands over to
	// the 3D camera at the same scale (AElectroFlyPawn::ArriveAt) and fades out over it (0.8 s)
	bool bPin = false;
	FString PinName, PinSub;  // U78: the place picked from the search (empty for a click)
	struct FSearchRow
	{
		FString Name, Sub, Key;
		uint8 Kind = 0;
		FVector2D W = FVector2D::ZeroVector;
	};
	TArray<FSearchRow> SearchRows;
	TArray<FString> SearchKinds;
	TArray<int32> SearchHits;
	TSharedPtr<class SWidget> SearchRoot;
	TSharedPtr<class SEditableTextBox> SearchBox;
	TSharedPtr<class SVerticalBox> SearchList;
	int32 PendingPick = -1;  // (picked or closed from inside Slate's own handlers: done on the next frame)
	bool bSearchClose = false;
	void LoadSearch();
	void SearchFor(const FString& Text);
	void CloseSearch();
	void DoPick(int32 Hit);
	FVector2D PinW = FVector2D::ZeroVector;  // the place clicked (cm)
	FVector PinStreet = FVector::ZeroVector;  // the street the player will stand on, when bPinWalk
	bool bPinWalk = false;
	float PinYaw = -90.f;  // the street's heading there (the player faces along it)
	FBox2D GoButton = FBox2D(ForceInit), CancelButton = FBox2D(ForceInit);  // where the card's buttons were drawn
	float GoAt = -1.f, FadeAt = -1.f;  // the zoom's and the fade's start (real seconds), -1 none
	FVector2D GoCentre0 = FVector2D::ZeroVector;
	float GoZoom0 = 1.f;
	void DrawPin(float Alpha);
	void DrawPinCard();
	void Arrive();
	FVector2D ToScreen(const FVector2D& World) const;  // full map
	FVector2D ToWorld(const FVector2D& Screen) const;
	void DrawArrow(const FVector2D& At, float Yaw, float Size);
	void DrawMinimap();
	void DrawFullMap(float Alpha = 1.f);  // Alpha < 1: fading out over the 3D world, the map alone
	void DrawHelp();
	// the ELECTRO fleet (AElectroFleet): its panel, its pins and labels in the city, its routes on a map
	class AElectroFleet* Fleet() const;
	void DrawFleetPanel();
	void DrawFleetWorld();
	void DrawGauge();
	void DrawMissionDone();  // the day's routing done: "GÖREV TAMAMLANDI" across the screen, as a driving game's
	float DoneAt = -1.f;  // when it was first seen done (the fade in)
	void Disc(const FVector2D& At, float R, const FLinearColor& C);  // a filled circle
	void DrawFleetOnMap(TFunctionRef<FVector2D(const FVector2D&)> ToMap, const FBox2D& Clip, float Dot);
	bool DrawLoading();  // true while it covers the screen
	TArray<uint8> PinSeen;  // per plan node: in sight of the camera (not behind a building), checked a few a frame
	int32 PinNext = 0;
	int32 Pending(FString& What) const;

	UPROPERTY() TObjectPtr<UTexture2D> Map;
	float X0 = 0.f, Y0 = 0.f, Span = 1.f;  // cm: the image's north-west corner and its side
	bool bMap = false;
	bool bHelp = false;
	UPROPERTY() TObjectPtr<UTexture2D> Loading;
	// the maps' icons (make_ui_images.py): charger, delivery point waiting / being served / delivered, depot, van
	UPROPERTY() TObjectPtr<UTexture2D> IconCharger;
	UPROPERTY() TObjectPtr<UTexture2D> IconCustomer;
	UPROPERTY() TObjectPtr<UTexture2D> IconServing;
	UPROPERTY() TObjectPtr<UTexture2D> IconDelivered;
	UPROPERTY() TObjectPtr<UTexture2D> IconDepot;
	UPROPERTY() TObjectPtr<UTexture2D> IconVan;
	UPROPERTY() TObjectPtr<UTexture2D> MissionTitle;
	UPROPERTY() TObjectPtr<class USoundBase> SoundDelivered;  // make_ui_sounds.py's chime
	FString BannerTitle, BannerSub;
	float BannerAt = -1.f;
	void DrawDriving();  // at the wheel: the next stop and how far, the hand-over's progress, the banner
	TArray<bool> WasCharging;  // each van last frame: a note when one starts charging
	bool bLoading = true;
	float LoadedAt = -1.f;  // when the world was ready (the fade starts)
	int32 MostPending = 1;
	FString Note;
	float NoteUntil = 0.f;
	float MapZoom = 1.f;
	FVector2D Centre = FVector2D::ZeroVector;  // world cm at the screen's middle
	bool bDrag = false;
	bool bMoved = false;
	bool bClick = false;  // a click on the map not yet taken (taken while drawing, the Canvas there)
	void TakeClick();
	FVector2D DragMouse = FVector2D::ZeroVector;
	FVector2D DragCentre = FVector2D::ZeroVector;
};
