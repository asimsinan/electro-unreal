#pragma once

#include "CoreMinimal.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/GameModeBase.h"
#include "ElectroGameMode.generated.h"

// The free-flying camera (WASD, mouse, E/Q up and down): ADefaultPawn without its sphere. The sphere is hidden from
// its owner but stayed in Lumen's scene: a dark dome in the sea's reflection under the camera.
// Speed for a city: 40 m/s, the mouse wheel or + and - step it (x1.5 a step, 5-2,000 m/s), Shift holds it at five
// times; higher up it goes faster by itself (x1 under 100 m, x10 at 1 km, up to x30). V: a bird's-eye view 800 m over
// the place, looking down; V again goes back. M: the 2D map (AElectroHUD). T and G move the time of day an hour on or back, P lets it run.
UCLASS()
class ELECTROWORLD_API AElectroFlyPawn : public ADefaultPawn
{
	GENERATED_BODY()

public:
	AElectroFlyPawn();
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void Tick(float DeltaSeconds) override;

private:
	void Faster();
	void Slower();
	void ToggleMap();
	void MapPress();
	void MapRelease();
	class AElectroHUD* Hud() const;
	void ShowSpeed() const;
	void BirdsEye();
	void BoostOn() { bBoost = true; }
	void BoostOff() { bBoost = false; }
	void HourOn() { StepTime(1.f); }
	void HourBack() { StepTime(-1.f); }
	void StepTime(float Hours);
	void RunTime();

	float Speed = 4000.f;  // cm/s
	bool bBoost = false;
	bool bAbove = false;  // in the bird's-eye view
	FVector Before;  // where V was pressed
	FRotator BeforeRot;
};

// The world's game mode: for now the free-flying camera.
UCLASS()
class ELECTROWORLD_API AElectroGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AElectroGameMode();
};
