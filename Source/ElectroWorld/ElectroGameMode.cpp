#include "ElectroGameMode.h"
#include "GameFramework/DefaultPawn.h"

AElectroGameMode::AElectroGameMode()
{
	DefaultPawnClass = ADefaultPawn::StaticClass();
}
