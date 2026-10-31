#pragma once

#include "CoreMinimal.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/GameModeBase.h"
#include "ElectroGameMode.generated.h"

// The free-flying camera (WASD, mouse, E/Q up and down): ADefaultPawn without its sphere. The sphere is hidden from
// its owner but stayed in Lumen's scene: a dark dome in the sea's reflection under the camera.
UCLASS()
class ELECTROWORLD_API AElectroFlyPawn : public ADefaultPawn
{
	GENERATED_BODY()

public:
	AElectroFlyPawn();
};

// The world's game mode: for now the free-flying camera.
UCLASS()
class ELECTROWORLD_API AElectroGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AElectroGameMode();
};
