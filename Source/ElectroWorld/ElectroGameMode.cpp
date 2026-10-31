#include "ElectroGameMode.h"
#include "Components/StaticMeshComponent.h"

AElectroFlyPawn::AElectroFlyPawn()
{
	if (UStaticMeshComponent* Mesh = GetMeshComponent())
	{
		Mesh->SetVisibility(false);
		Mesh->SetCastShadow(false);
		Mesh->bAffectDistanceFieldLighting = false;
	}
}

AElectroGameMode::AElectroGameMode()
{
	DefaultPawnClass = AElectroFlyPawn::StaticClass();
}
