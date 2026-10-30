#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "ElectroGameMode.generated.h"

// The world's game mode: for now a free-flying camera (ADefaultPawn: WASD, mouse, E/Q up and down).
UCLASS()
class ELECTROWORLD_API AElectroGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AElectroGameMode();
};
