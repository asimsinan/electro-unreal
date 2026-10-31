#include "ElectroInstances.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"

AElectroInstances::AElectroInstances()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AElectroInstances::OnConstruction(const FTransform& Transform)
{
	Super::OnConstruction(Transform);
	Build();
}

void AElectroInstances::BeginPlay()  // the components made in the editor are not saved with the level: made again here
{
	Super::BeginPlay();
	Build();
}

void AElectroInstances::Build()
{
	TArray<UHierarchicalInstancedStaticMeshComponent*> Old;
	GetComponents(Old);
	for (UHierarchicalInstancedStaticMeshComponent* C : Old)
	{
		C->DestroyComponent();
	}
	for (const FElectroInstanceSet& S : Sets)
	{
		if (!S.Mesh || S.Transforms.Num() == 0)
		{
			continue;
		}
		UHierarchicalInstancedStaticMeshComponent* C = NewObject<UHierarchicalInstancedStaticMeshComponent>(this);
		C->SetStaticMesh(S.Mesh);
		C->SetupAttachment(RootComponent);
		C->SetCullDistances(0, CullDistance);
		C->SetMobility(EComponentMobility::Static);
		C->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);  // trees, lamps, clutter: the third-person camera's arm passes them
		C->RegisterComponent();
		C->AddInstances(S.Transforms, false, true);
	}
}
