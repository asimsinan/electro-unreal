#include "ElectroStreet.h"
#include "ElectroFleet.h"
#include "ElectroInstances.h"
#include "ElectroWorld.h"
#include "Animation/AnimationAsset.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/AudioComponent.h"
#include "Sound/AmbientSound.h"
#include "Sound/SoundBase.h"
#include "Sound/SoundAttenuation.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/DirectionalLight.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkyLight.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ChaosClothAsset/ClothComponent.h"
#include "ChaosClothAsset/ClothAssetBase.h"
#include "Materials/MaterialParameterCollection.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
bool CameraAt(const UWorld* World, FVector& Out)
{
	const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->PlayerCameraManager)
	{
		return false;
	}
	Out = PC->PlayerCameraManager->GetCameraLocation();
	return true;
}
}

void FElectroPath::At(float S, FVector& Pos, FVector& Dir) const
{
	S = FMath::Clamp(S, 0.f, Length());
	int32 Lo = 0, Hi = Cum.Num() - 1;  // the segment holding S
	while (Hi - Lo > 1)
	{
		const int32 Mid = (Lo + Hi) / 2;
		(Cum[Mid] <= S ? Lo : Hi) = Mid;
	}
	const float SegLen = FMath::Max(Cum[Hi] - Cum[Lo], 1.f);
	Pos = FMath::Lerp(P[Lo], P[Hi], (S - Cum[Lo]) / SegLen);
	Dir = (P[Hi] - P[Lo]).GetSafeNormal();
}

bool ElectroLoadPaths(const FString& Key, TArray<FElectroPath>& Out)
{
	FString Text;
	const FString File = FPaths::ProjectContentDir() / TEXT("Data/street.json");
	if (!FFileHelper::LoadFileToString(Text, *File))
	{
		UE_LOG(LogElectro, Warning, TEXT("street data missing: %s"), *File);
		return false;
	}
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid())
	{
		return false;
	}
	const bool bLanes = Key == TEXT("lanes");
	for (const TSharedPtr<FJsonValue>& V : Root->GetArrayField(Key))
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		const TArray<TSharedPtr<FJsonValue>>& C = O->GetArrayField(TEXT("p"));
		FElectroPath Path;
		for (int32 i = 0; i + 2 < C.Num(); i += 3)
		{
			Path.P.Add(FVector(C[i]->AsNumber(), C[i + 1]->AsNumber(), C[i + 2]->AsNumber()));
			Path.Cum.Add(Path.Cum.Num() ? Path.Cum.Last() + FVector::Dist(Path.P.Last(), Path.P[Path.P.Num() - 2]) : 0.f);
		}
		Path.V = bLanes ? O->GetNumberField(TEXT("v")) * 100.f : O->GetNumberField(TEXT("d"));
		if (Path.P.Num() > 1 && Path.Length() > 100.f)
		{
			Out.Add(MoveTemp(Path));
		}
	}
	return Out.Num() > 0;
}

// ---------------------------------------------------------------- traffic

AElectroTraffic::AElectroTraffic()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AElectroTraffic::BeginPlay()
{
	Super::BeginPlay();
	if (!ElectroLoadPaths(TEXT("lanes"), Lanes) || Kinds.Num() == 0)
	{
		return;
	}
	// which lanes go on from each lane's end: their start within 6 m (a junction; further it may be the next street
	// behind the houses), not the same road back
	TMap<FIntPoint, TArray<int32>> Starts;
	auto Cell = [](const FVector& P) { return FIntPoint(FMath::FloorToInt(P.X / 2000.f), FMath::FloorToInt(P.Y / 2000.f)); };
	for (int32 i = 0; i < Lanes.Num(); ++i)
	{
		Starts.FindOrAdd(Cell(Lanes[i].P[0])).Add(i);
	}
	Next.SetNum(Lanes.Num());
	for (int32 i = 0; i < Lanes.Num(); ++i)
	{
		const FVector End = Lanes[i].P.Last();
		const FVector EndDir = (End - Lanes[i].P[Lanes[i].P.Num() - 2]).GetSafeNormal2D();
		const FIntPoint C = Cell(End);
		for (int32 dx = -1; dx <= 1; ++dx)
		{
			for (int32 dy = -1; dy <= 1; ++dy)
			{
				if (const TArray<int32>* L = Starts.Find(C + FIntPoint(dx, dy)))
				{
					for (int32 j : *L)
					{
						const FVector StartDir = (Lanes[j].P[1] - Lanes[j].P[0]).GetSafeNormal2D();
						if (j != i && FVector::Dist(Lanes[j].P[0], End) < 600.f && FVector::DotProduct(EndDir, StartDir) > -.6f)
						{
							Next[i].Add(j);
						}
					}
				}
			}
		}
	}
}

static FIntPoint CarCell(const FVector& P);

// two cars' bodies on the ground (middles, headings, half lengths and widths, cm) overlapping: the separating axis test
static bool Overlap2D(const FVector& Ca, const FVector& Fa, float La, float Wa, const FVector& Cb, const FVector& Fb, float Lb, float Wb)
{
	const FVector2D A2 = FVector2D(Fa.X, Fa.Y).GetSafeNormal(), B2 = FVector2D(Fb.X, Fb.Y).GetSafeNormal();
	const FVector2D Ra(-A2.Y, A2.X), Rb(-B2.Y, B2.X), D(Cb.X - Ca.X, Cb.Y - Ca.Y);
	for (const FVector2D& Ax : {A2, Ra, B2, Rb})
	{
		const float Pa = La * FMath::Abs(Ax | A2) + Wa * FMath::Abs(Ax | Ra);
		const float Pb = Lb * FMath::Abs(Ax | B2) + Wb * FMath::Abs(Ax | Rb);
		if (FMath::Abs(D | Ax) > Pa + Pb)
		{
			return false;
		}
	}
	return true;
}

bool AElectroTraffic::Clear(int32 i, const FVector& Mid, const FVector& Fwd, bool bAheadOnly) const
{
	// (only the cars ahead of where it is now: one already in it from behind does not hold it back, it moves away)
	const FCar& C = Cars[i];
	const float La = (KindLen.IsValidIndex(C.Kind) ? KindLen[C.Kind] : 450.f) * .5f + 40.f, Wa = (KindHalfW.IsValidIndex(C.Kind) ? KindHalfW[C.Kind] : 95.f) + 15.f;
	const FIntPoint Cc = CarCell(Mid);
	for (int32 dx = -1; dx <= 1; ++dx)
	{
		for (int32 dy = -1; dy <= 1; ++dy)
		{
			if (const TArray<int32>* L = Grid.Find(Cc + FIntPoint(dx, dy)))
			{
				for (int32 j : *L)
				{
					const FCar& O = Cars[j];
					if (j == i || FMath::Abs(O.Mid.Z - Mid.Z) > 400.f || (bAheadOnly && FVector::DotProduct(O.Mid - C.Mid, Fwd) <= 0.f))
					{
						continue;
					}
					if (Overlap2D(Mid, Fwd, La, Wa, O.Mid, O.Fwd, (KindLen.IsValidIndex(O.Kind) ? KindLen[O.Kind] : 450.f) * .5f, KindHalfW.IsValidIndex(O.Kind) ? KindHalfW[O.Kind] : 95.f))
					{
						return false;
					}
				}
			}
		}
	}
	for (const FElectroBody& T : Trams)  // U81: the tram (its body grown 1 m, so a car stops short of its track)
	{
		if ((!bAheadOnly || FVector::DotProduct(T.Mid - C.Mid, Fwd) > 0.f) && Overlap2D(Mid, Fwd, La, Wa, T.Mid, T.Fwd, T.HalfLen + 100.f, T.HalfW + 100.f))
		{
			return false;
		}
	}
	return true;
}

void AElectroTraffic::Body(int32 Lane, float S, int32 Kind, FVector& Mid, FVector& Fwd) const
{
	const FElectroPath& L = Lanes[Lane];
	const float Half = (KindLen.IsValidIndex(Kind) ? KindLen[Kind] : 450.f) * .5f;
	FVector P, Dir, Rear, Front, D;
	L.At(S, P, Dir);
	if (S - Half >= 0.f) { L.At(S - Half, Rear, D); } else { Rear = P - Dir * Half; }
	if (S + Half <= L.Length()) { L.At(S + Half, Front, D); } else { Front = P + Dir * Half; }
	Fwd = (Front - Rear).GetSafeNormal();
	Mid = Rear + Fwd * Half;
}

bool AElectroTraffic::Respawn(int32 i, const FVector& Cam, const FVector& CamFwd, bool bCam)
{
	FCar& C = Cars[i];
	for (int32 Try = 0; Try < 24; ++Try)
	{
		const int32 L = Rng.RandRange(0, Lanes.Num() - 1);
		if ((OnRoute.IsValidIndex(L) && OnRoute[L]) || Lanes[L].Length() < 2000.f)
		{
			continue;
		}
		const float S = Rng.FRandRange(500.f, Lanes[L].Length() - 500.f);
		FVector M, D;
		Body(L, S, C.Kind, M, D);
		const bool bSeen = bCam && FVector::DistSquared2D(M, Cam) < 12000.f * 12000.f && FVector::DotProduct(M - Cam, CamFwd) > 0.f;
		if (!bSeen && Clear(i, M, D, false))
		{
			C.Lane = L;
			C.S = S;
			C.Mid = M;
			C.Fwd = D;
			C.Wait = 0.f;
			return true;
		}
	}
	return false;
}

void AElectroTraffic::Spawn()
{
	// the lanes' heights (the street data's) onto the city's ground as it is built: every point traced from 3 m over it
	// to 6 m under (nothing there, or the ground right at the start: from 10 m over), past the props, the vans and the
	// people (where the data's height was low or high a car sank into the road, up to 3 m, or stood over it)
	{
		GroundQ = FCollisionQueryParams(TEXT("ElectroTraffic"), true, this);
		for (TActorIterator<AElectroInstances> It(GetWorld()); It; ++It)
		{
			GroundQ.AddIgnoredActor(*It);
		}
		for (TActorIterator<AElectroFleet> It(GetWorld()); It; ++It)
		{
			GroundQ.AddIgnoredActor(*It);
		}
		for (TActorIterator<AElectroCrowd> It(GetWorld()); It; ++It)
		{
			GroundQ.AddIgnoredActor(*It);
		}
		const FCollisionQueryParams& Q = GroundQ;
		for (const UStaticMesh* K : Kinds)
		{
			KindLen.Add(K ? K->GetBoundingBox().Max.X - FMath::Min(K->GetBoundingBox().Min.X, 0.f) : 450.f);
			KindRear.Add(K ? FMath::Min(K->GetBoundingBox().Min.X, 0.f) : 0.f);
			KindLift.Add(K ? FMath::Max(-K->GetBoundingBox().Min.Z, 0.f) : 0.f);
			KindHalfW.Add(K ? FMath::Min(FMath::Max(K->GetBoundingBox().Max.Y, -K->GetBoundingBox().Min.Y), 125.f) : 95.f);  // (one model's box is 4.2 m wide)
		}
		int32 Points = 0, Off = 0;
		float Worst = 0.f;
		FHitResult Hit;
		for (FElectroPath& L : Lanes)
		{
			for (int32 k = 0; k < L.P.Num(); ++k)
			{
				FVector& P = L.P[k];
				const bool bNear = GetWorld()->LineTraceSingleByChannel(Hit, P + FVector(0, 0, 300.f), P - FVector(0, 0, 600.f), ECC_Visibility, Q)
					&& Hit.ImpactPoint.Z < P.Z + 280.f;
				if (bNear || GetWorld()->LineTraceSingleByChannel(Hit, P + FVector(0, 0, 1000.f), P - FVector(0, 0, 600.f), ECC_Visibility, Q))
				{
					const float Dz = FMath::Abs(Hit.ImpactPoint.Z - P.Z);
					Off += Dz > 20.f;
					Worst = FMath::Max(Worst, Dz);
					P.Z = Hit.ImpactPoint.Z;
				}
				++Points;
				if (k > 0)
				{
					L.Cum[k] = L.Cum[k - 1] + FVector::Dist(L.P[k - 1], P);
				}
			}
		}
		UE_LOG(LogElectro, Display, TEXT("Traffic: lanes onto the ground: %d points, %d off by more than 20 cm (at most %.0f cm)"), Points, Off, Worst);
	}
	// the lanes on the fleet's routes (any point of them in its cells: along them or across them): none of the cars
	// there, now or later; the vans' streets are theirs alone
	OnRoute.Init(false, Lanes.Num());
	if (TActorIterator<AElectroFleet> It(GetWorld()); It && It->RouteCells().Num())
	{
		const TSet<FIntPoint>& Cells = It->RouteCells();
		int32 Marked = 0;
		for (int32 i = 0; i < Lanes.Num(); ++i)
		{
			int32 In = 0, All = 0;
			for (float S = 0.f; S <= Lanes[i].Length(); S += 400.f, ++All)
			{
				FVector P, D;
				Lanes[i].At(S, P, D);
				In += Cells.Contains(AElectroFleet::RouteCell(P)) ? 1 : 0;
			}
			OnRoute[i] = In > 0;
			Marked += OnRoute[i] ? 1 : 0;
		}
		UE_LOG(LogElectro, Display, TEXT("Traffic: %d lanes on the vans' routes, kept clear"), Marked);
	}
	// the cars: every lane gets its share by length, at random places along it
	FParse::Value(FCommandLine::Get(), TEXT("-TrafficCars="), MaxCars);  // for timing
	float WSum = 0.f;
	for (int32 k = 0; k < Kinds.Num(); ++k)
	{
		WSum += Weights.IsValidIndex(k) ? Weights[k] : 1.f;
	}
	Xf.SetNum(Kinds.Num());
	for (int32 i = 0; i < Lanes.Num() && Cars.Num() < MaxCars; ++i)
	{
		const int32 N = OnRoute[i] ? 0 : FMath::FloorToInt(Lanes[i].Length() / Spacing + Rng.FRand());
		for (int32 n = 0; n < N && Cars.Num() < MaxCars; ++n)
		{
			FCar C;
			C.Lane = i;
			C.S = Lanes[i].Length() * (n + Rng.FRandRange(.1f, .9f)) / N;
			float Pick = Rng.FRand() * WSum;
			for (C.Kind = 0; C.Kind < Kinds.Num() - 1; ++C.Kind)
			{
				Pick -= Weights.IsValidIndex(C.Kind) ? Weights[C.Kind] : 1.f;
				if (Pick <= 0.f)
				{
					break;
				}
			}
			FTransform T;
			Place(C, T, FVector(1e9f));
			Cars.Add(C);  // (for Clear: the grid holds the ones placed so far)
			if (!Clear(Cars.Num() - 1, C.Mid, C.Fwd, false))  // another's body here: none
			{
				Cars.Pop();
				continue;
			}
			Cars.Last().Index = Xf[C.Kind].Num();
			Xf[C.Kind].Add(T);
			Grid.FindOrAdd(CarCell(C.Mid)).Add(Cars.Num() - 1);
		}
	}
	for (int32 k = 0; k < Kinds.Num(); ++k)
	{
		UInstancedStaticMeshComponent* Comp = NewObject<UInstancedStaticMeshComponent>(this);
		Comp->SetStaticMesh(Kinds[k]);
		for (const TPair<FName, TObjectPtr<UMaterialInterface>>& O : Overrides)
		{
			Comp->SetMaterialByName(O.Key, O.Value);
		}
		if (Paints.IsValidIndex(k) && Paints[k])
		{
			Comp->SetMaterialByName(PaintSlot, Paints[k]);
		}
		if (Plates.IsValidIndex(k) && Plates[k])
		{
			Comp->SetMaterialByName(PlateSlot, Plates[k]);
		}
		Comp->InstancingRandomSeed = 5381 + k;  // PerInstanceRandom (a plate per car), fixed from run to run
		Comp->SetupAttachment(RootComponent);
		Comp->SetMobility(EComponentMobility::Movable);
		Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Comp->SetCullDistances(0, CullDistance);
		Comp->bAffectDistanceFieldLighting = false;
		Comp->RegisterComponent();
		Comp->AddInstances(Xf[k], false, true);
		Comps.Add(Comp);
	}
	Grid.Reset();
	UE_LOG(LogElectro, Display, TEXT("Traffic: %d lanes, %d cars"), Lanes.Num(), Cars.Num());
}

int32 AElectroTraffic::NextLane(int32 Lane)
{
	// one of the lanes going on from here, not onto a van's route; none: somewhere else off the routes
	TArray<int32, TInlineAllocator<8>> Ok;
	for (int32 j : Next[Lane])
	{
		if (!OnRoute.IsValidIndex(j) || !OnRoute[j])
		{
			Ok.Add(j);
		}
	}
	if (Ok.Num())
	{
		return Ok[Rng.RandRange(0, Ok.Num() - 1)];
	}
	for (int32 Try = 0; Try < 32; ++Try)
	{
		const int32 j = Rng.RandRange(0, Lanes.Num() - 1);
		if (!OnRoute.IsValidIndex(j) || !OnRoute[j])
		{
			return j;
		}
	}
	return Rng.RandRange(0, Lanes.Num() - 1);
}

static FIntPoint CarCell(const FVector& P) { return FIntPoint(FMath::FloorToInt(P.X / 1000.f), FMath::FloorToInt(P.Y / 1000.f)); }

void AElectroTraffic::CarBodies(const FVector& P, float R, TArray<FElectroBody>& Out) const
{
	const FIntPoint A = CarCell(P - FVector(R, R, 0.f)), B = CarCell(P + FVector(R, R, 0.f));
	for (int32 x = A.X; x <= B.X; ++x)
	{
		for (int32 y = A.Y; y <= B.Y; ++y)
		{
			if (const TArray<int32>* L = Grid.Find(FIntPoint(x, y)))
			{
				for (int32 i : *L)
				{
					const FCar& C = Cars[i];
					if (FVector::DistSquared2D(C.Mid, P) < R * R)
					{
						FElectroBody Bd;
						Bd.Mid = C.Mid;
						Bd.Fwd = C.Fwd;
						Bd.HalfLen = KindLen.IsValidIndex(C.Kind) ? KindLen[C.Kind] * .5f : 230.f;
						Bd.HalfW = KindHalfW.IsValidIndex(C.Kind) ? KindHalfW[C.Kind] : 95.f;
						Out.Add(Bd);
					}
				}
			}
		}
	}
}

bool AElectroTraffic::Blocking(const FVector& From, const FVector& Dir, float Len, float HalfWidth) const
{
	const FVector To = From + Dir * Len;
	const FIntPoint A = CarCell(FVector(FMath::Min(From.X, To.X) - HalfWidth - 300.f, FMath::Min(From.Y, To.Y) - HalfWidth - 300.f, 0.f));
	const FIntPoint B = CarCell(FVector(FMath::Max(From.X, To.X) + HalfWidth + 300.f, FMath::Max(From.Y, To.Y) + HalfWidth + 300.f, 0.f));
	for (int32 x = A.X; x <= B.X; ++x)
	{
		for (int32 y = A.Y; y <= B.Y; ++y)
		{
			if (const TArray<int32>* L = Grid.Find(FIntPoint(x, y)))
			{
				for (int32 i : *L)
				{
					const FCar& C = Cars[i];
					const FVector G = C.Mid - From;
					const float Ahead = FVector::DotProduct(G, Dir), Half = KindLen.IsValidIndex(C.Kind) ? KindLen[C.Kind] * .5f : 230.f;
					if (Ahead > -Half && Ahead < Len + Half && FMath::Abs(FVector::CrossProduct(Dir, G).Z) < HalfWidth + 95.f && FMath::Abs(G.Z) < 300.f)
					{
						return true;
					}
				}
			}
		}
	}
	return false;
}

FVector AElectroTraffic::PushOut(const FVector& P, float R) const
{
	FVector Out = FVector::ZeroVector;
	const FIntPoint C = CarCell(P);
	for (int32 dx = -1; dx <= 1; ++dx)
	{
		for (int32 dy = -1; dy <= 1; ++dy)
		{
			if (const TArray<int32>* L = Grid.Find(C + FIntPoint(dx, dy)))
			{
				for (int32 i : *L)
				{
					// the car a box its length by 1.9 m round its middle: out of its nearer long side or end
					const FCar& Car = Cars[i];
					const FVector Fwd = Car.Fwd, Rt(-Fwd.Y, Fwd.X, 0.f);
					const FVector G = P - Car.Mid;
					const float A = FVector::DotProduct(G, Fwd), B = FVector::DotProduct(G, Rt);
					const float Ia = (KindLen.IsValidIndex(Car.Kind) ? KindLen[Car.Kind] * .5f : 230.f) + R - FMath::Abs(A), Ib = 95.f + R - FMath::Abs(B);
					if (Ia > 0.f && Ib > 0.f && FMath::Abs(G.Z) < 300.f)
					{
						Out += Ia < Ib ? Fwd * FMath::Sign(A) * Ia : Rt * FMath::Sign(B) * Ib;
					}
				}
			}
		}
	}
	return Out;
}

void AElectroTraffic::Place(FCar& C, FTransform& Out, const FVector& Cam) const
{
	// S its middle; the model's origin its rear (its length ahead of it): the rear and the front each on the lane
	// (straight on past its ends), the body from one to the other, not along the lane at the rear only (its nose had
	// gone into the road where the slope grew, a bus's by most); near the camera (300 m) both on the ground as traced,
	// and the whole lifted by what the ground at its middle stands over the line between them (a crest under it)
	const FElectroPath& L = Lanes[C.Lane];
	const float Half = (KindLen.IsValidIndex(C.Kind) ? KindLen[C.Kind] : 450.f) * .5f;
	FVector Mid, Dir, Rear, Front, D;
	L.At(C.S, Mid, Dir);
	if (C.S - Half >= 0.f)
	{
		L.At(C.S - Half, Rear, D);
	}
	else
	{
		Rear = Mid - Dir * Half;
	}
	if (C.S + Half <= L.Length())
	{
		L.At(C.S + Half, Front, D);
	}
	else
	{
		Front = Mid + Dir * Half;
	}
	if (FVector::DistSquared2D(Mid, Cam) < 3e4f * 3e4f)
	{
		FHitResult Hit;
		for (FVector* E : {&Rear, &Front})
		{
			if (GetWorld()->LineTraceSingleByChannel(Hit, *E + FVector(0, 0, 150.f), *E - FVector(0, 0, 250.f), ECC_Visibility, GroundQ))
			{
				E->Z = Hit.ImpactPoint.Z;
			}
		}
		const FVector Centre = (Rear + Front) * .5f;
		if (GetWorld()->LineTraceSingleByChannel(Hit, Centre + FVector(0, 0, 150.f), Centre - FVector(0, 0, 250.f), ECC_Visibility, GroundQ) && Hit.ImpactPoint.Z > Centre.Z)
		{
			Rear.Z += Hit.ImpactPoint.Z - Centre.Z;
			Front.Z += Hit.ImpactPoint.Z - Centre.Z;
		}
	}
	const FVector Body = Front - Rear;
	const FRotator Rot(FMath::RadiansToDegrees(FMath::Atan2(Body.Z, FMath::Max(Body.Size2D(), 1.f))), FMath::RadiansToDegrees(FMath::Atan2(Body.Y, Body.X)), 0.f);
	C.Fwd = Rot.Vector();
	C.Mid = Rear + C.Fwd * Half;
	Out = FTransform(Rot, Rear - C.Fwd * (KindRear.IsValidIndex(C.Kind) ? KindRear[C.Kind] : 0.f)
		+ Rot.RotateVector(FVector(0, 0, KindLift.IsValidIndex(C.Kind) ? KindLift[C.Kind] : 0.f)));
}

void AElectroTraffic::UpdateSound(const FVector& Cam, float Dt)
{
	if (SoundAt < 0.f)  // the first time: the level's hum, and the cars' loop beside it
	{
		SoundAt = 0.f;
		for (TActorIterator<AAmbientSound> It(GetWorld()); It; ++It)
		{
			UAudioComponent* A = It->GetAudioComponent();
			if (A && A->Sound && A->Sound->GetName() == TEXT("city"))
			{
				HumComp = A;
			}
		}
		if (USoundBase* Busy = LoadObject<USoundBase>(nullptr, TEXT("/Game/Sound/city_busy.city_busy")))
		{
			BusyComp = NewObject<UAudioComponent>(this);
			BusyComp->SetSound(Busy);
			BusyComp->bAllowSpatialization = false;
			BusyComp->bAutoActivate = false;
			BusyComp->SetupAttachment(RootComponent);
			BusyComp->RegisterComponent();
			BusyComp->SetVolumeMultiplier(.001f);
			BusyComp->Play();
		}
		UE_LOG(LogElectro, Display, TEXT("Traffic sound: hum %s, cars going by %s"), HumComp ? TEXT("found") : TEXT("missing"), BusyComp ? TEXT("on") : TEXT("missing"));
	}
	SoundAt += Dt;
	if (SoundAt > .25f)  // the cars counted 4 times a second
	{
		SoundAt = 0.f;
		int32 N60 = 0, N200 = 0;
		for (const FCar& C : Cars)
		{
			const float D = FVector::DistSquared(C.Mid, Cam);
			N60 += D < 6000.f * 6000.f;
			N200 += D < 20000.f * 20000.f;
		}
		HumWant = .06f + .29f * FMath::Clamp(N200 / 25.f, 0.f, 1.f);
		BusyWant = .55f * FMath::Clamp(N60 / 5.f, 0.f, 1.f);
	}
	// eased (about 1.5 s), so a car turning off does not cut the sound
	HumVol = FMath::FInterpTo(HumVol, HumWant, Dt, .7f);
	BusyVol = FMath::FInterpTo(BusyVol, BusyWant, Dt, .7f);
	if (HumComp)
	{
		HumComp->SetVolumeMultiplier(HumVol);
	}
	if (BusyComp)
	{
		BusyComp->SetVolumeMultiplier(FMath::Max(BusyVol, .001f));
	}
}

void AElectroTraffic::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bSpawned && Lanes.Num() && Kinds.Num())
	{
		bSpawned = true;
		Spawn();
		return;
	}
	if (Cars.Num() == 0)
	{
		return;
	}
	Trams.Reset();
	for (TActorIterator<AElectroBoats> It(GetWorld()); It; ++It)
	{
		It->TramBodies(FVector::ZeroVector, 1.e8f, Trams);
	}
	const float Dt = FMath::Min(DeltaSeconds, .1f);
	Grid.Reset();
	for (int32 i = 0; i < Cars.Num(); ++i)
	{
		Grid.FindOrAdd(CarCell(Cars[i].Mid)).Add(i);
	}
	// what a car stops for, ahead of it on its way (from its middle, 9 m, a bus 11 m; 1.7 m either side of its line):
	// the player walking, a van of the fleet (2.2 m wide), someone walking (near the camera, where the people are),
	// another car (two waiting on each other: the first in the list goes; waited 8 s: it goes anyway)
	static TWeakObjectPtr<AElectroCrowd> Crowd;
	static TWeakObjectPtr<AElectroFleet> Fleet;
	if (!Crowd.IsValid())
	{
		TActorIterator<AElectroCrowd> It(GetWorld());
		Crowd = It ? *It : nullptr;
	}
	if (!Fleet.IsValid())
	{
		TActorIterator<AElectroFleet> It(GetWorld());
		Fleet = It ? *It : nullptr;
	}
	TArray<FVector, TInlineAllocator<8>> Vans;
	if (Fleet.IsValid())
	{
		for (int32 v = 0; v < Fleet->Vehicles().Num(); ++v)
		{
			if (const UStaticMeshComponent* T = Fleet->TruckOf(v); T && T->IsVisible())
			{
				Vans.Add(T->GetComponentLocation());
			}
		}
	}
	const APawn* Player = GetWorld()->GetFirstPlayerController() ? GetWorld()->GetFirstPlayerController()->GetPawn() : nullptr;
	const FVector Me = Player ? Player->GetActorLocation() - FVector(0, 0, 165.f) : FVector(1e9);
	FVector Cam;
	const bool bCam = CameraAt(GetWorld(), Cam);
	TArray<int32> Blocker;
	Blocker.Init(-1, Cars.Num());
	TBitArray<> Stop(false, Cars.Num());
	for (int32 i = 0; i < Cars.Num(); ++i)
	{
		const FCar& C = Cars[i];
		const FVector Pos = C.Mid, Fwd = C.Fwd, Rt(-Fwd.Y, Fwd.X, 0.f);
		const float Reach = C.Kind == Kinds.Num() - 1 ? 1100.f : 900.f;
		auto InFront = [&](const FVector& P, float Half)
		{
			const FVector G = P - Pos;
			const float A = FVector::DotProduct(G, Fwd);
			return A > 0.f && A < Reach && FMath::Abs(FVector::DotProduct(G, Rt)) < Half && FMath::Abs(G.Z) < 400.f;
		};
		bool bStop = InFront(Me, 170.f);
		for (const FVector& V : Vans)
		{
			bStop = bStop || InFront(V - Fwd * 320.f, 210.f) || InFront(V, 210.f);
		}
		// a van's route across its way: on it, it never waits to cross (it gets across), but for what is right in front of
		// it it stops still (U67: on a route's cell it had stopped for nothing, through a van or someone in front: "hiçbir
		// araç hiçbir aracın içinden geçememeli"); before it, it waits while a van is within 50 m of where it would cross
		if (Fleet.IsValid())
		{
			const TSet<FIntPoint>& Route = Fleet->RouteCells();
			if (Route.Contains(AElectroFleet::RouteCell(Pos)))
			{
				if (!bStop && bCam && Crowd.IsValid() && FVector::DistSquared2D(Pos, Cam) < 15000.f * 15000.f)
				{
					bStop = Crowd->Blocking(Pos + Fwd * 200.f, Fwd, Reach - 200.f, 150.f);
				}
				Stop[i] = bStop;
				continue;
			}
			const FVector Cross = Pos + Fwd * 600.f;
			if (Route.Contains(AElectroFleet::RouteCell(Cross)))
			{
				for (const FVector& V : Vans)
				{
					bStop = bStop || FVector::DistSquared2D(V, Cross) < 5000.f * 5000.f;
				}
			}
		}
		if (!bStop && bCam && Crowd.IsValid() && FVector::DistSquared2D(Pos, Cam) < 15000.f * 15000.f)
		{
			bStop = Crowd->Blocking(Pos + Fwd * 200.f, Fwd, Reach - 200.f, 150.f);
		}
		Stop[i] = bStop;
		if (bStop)
		{
			continue;
		}
		float Nearest = 1e9f;
		const FIntPoint Cc = CarCell(Pos + Fwd * 500.f);
		for (int32 dx = -1; dx <= 1; ++dx)
		{
			for (int32 dy = -1; dy <= 1; ++dy)
			{
				if (const TArray<int32>* L = Grid.Find(Cc + FIntPoint(dx, dy)))
				{
					for (int32 j : *L)
					{
						const FVector Pj = Cars[j].Mid;
						const float D = FVector::DistSquared2D(Pj, Pos);
						if (j != i && D < Nearest && InFront(Pj, 190.f))
						{
							Nearest = D;
							Blocker[i] = j;
						}
					}
				}
			}
		}
	}
	// moving: never into another's body; stuck on a car 8 s and out of sight (or 30 s): somewhere else (before: through
	// it after 8 s; far from the camera too, and those came into view in one another)
	FVector CamFwd = FVector::ForwardVector;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager)
	{
		CamFwd = PC->PlayerCameraManager->GetCameraRotation().Vector();
	}
	auto Near = [&](const FVector& P) { return bCam && FVector::DistSquared2D(P, Cam) < 40000.f * 40000.f; };
	static const bool bOld = FParse::Param(FCommandLine::Get(), TEXT("TrafficOld"));  // -TrafficOld: as before (for the comparison)
	auto Keep = [&](const FVector&) { return !bOld; };
	auto OutOfSight = [&](const FVector& P) { return !bCam || FVector::DistSquared2D(P, Cam) > 12000.f * 12000.f || FVector::DotProduct(P - Cam, CamFwd) < 0.f; };
	for (int32 i = 0; i < Cars.Num(); ++i)
	{
		FCar& C = Cars[i];
		const int32 j = Blocker[i];
		const bool bWait = Stop[i] || (j >= 0 && !(Blocker[j] == i && i < j));
		const bool bNear = Keep(C.Mid);
		if (bWait)
		{
			C.Wait += Dt;
			if (C.Wait < 8.f || bNear)
			{
				if (bNear && !Stop[i] && C.Wait >= 8.f && (OutOfSight(C.Mid) || C.Wait > 30.f))
				{
					Respawn(i, Cam, CamFwd, bCam);
				}
				continue;  // waits
			}
		}
		float S = C.S + Lanes[C.Lane].V * Dt;
		int32 Lane = C.Lane;
		while (S > Lanes[Lane].Length())
		{
			S -= Lanes[Lane].Length();
			Lane = NextLane(Lane);
		}
		if (bNear)
		{
			FVector M, D;
			Body(Lane, S, C.Kind, M, D);
			if (!Clear(i, M, D))
			{
				C.Wait += Dt;
				if (C.Wait >= 8.f && (OutOfSight(C.Mid) || C.Wait > 30.f))
				{
					Respawn(i, Cam, CamFwd, bCam);
				}
				continue;
			}
			C.Mid = M;  // (the cars after it this frame see it there)
			C.Fwd = D;
		}
		if (!bWait)
		{
			C.Wait = 0.f;
		}
		C.S = S;
		C.Lane = Lane;
	}
	// the queue on each lane: nobody closer than 3.5 m behind the car ahead (bumper to bumper; S is their middles)
	TMap<int32, TArray<int32>> OnLane;
	for (int32 i = 0; i < Cars.Num(); ++i)
	{
		OnLane.FindOrAdd(Cars[i].Lane).Add(i);
	}
	for (TPair<int32, TArray<int32>>& L : OnLane)
	{
		L.Value.Sort([this](int32 A, int32 B) { return Cars[A].S > Cars[B].S; });
		for (int32 k = 1; k < L.Value.Num(); ++k)
		{
			const FCar& Ahead = Cars[L.Value[k - 1]];
			FCar& Behind = Cars[L.Value[k]];
			if (Keep(Behind.Mid))  // (the bodies are kept apart as they move; pulled back here one could land in
			{                      // another, or many at the lane's start)
				continue;
			}
			const float Gap = (KindLen.IsValidIndex(Ahead.Kind) ? KindLen[Ahead.Kind] : 450.f) * .5f + (KindLen.IsValidIndex(Behind.Kind) ? KindLen[Behind.Kind] : 450.f) * .5f + 350.f;
			Behind.S = FMath::Min(Behind.S, Ahead.S - Gap);
			Behind.S = FMath::Max(Behind.S, 0.f);
		}
	}
	for (FCar& C : Cars)
	{
		Place(C, Xf[C.Kind][C.Index], bCam ? Cam : FVector(1e9f));
	}
	if (bCam)
	{
		UpdateSound(Cam, Dt);
	}
	// every 5 s: the cars within 400 m of the camera whose bodies overlap another's (for checking; should be none)
	static float CheckedAt = 0.f;
	if (bCam && GetWorld()->GetTimeSeconds() - CheckedAt > 5.f)
	{
		CheckedAt = GetWorld()->GetTimeSeconds();
		int32 NearCars = 0, Pairs = 0;
		TMap<FIntPoint, TArray<int32>> G;
		for (int32 i = 0; i < Cars.Num(); ++i)
		{
			if (Near(Cars[i].Mid))
			{
				++NearCars;
				G.FindOrAdd(CarCell(Cars[i].Mid)).Add(i);
			}
		}
		for (const TPair<FIntPoint, TArray<int32>>& Cell : G)
		{
			for (int32 i : Cell.Value)
			{
				for (int32 dx = -1; dx <= 1; ++dx)
				{
					for (int32 dy = -1; dy <= 1; ++dy)
					{
						if (const TArray<int32>* L = G.Find(Cell.Key + FIntPoint(dx, dy)))
						{
							for (int32 j : *L)
							{
								const FCar &A = Cars[i], &B = Cars[j];
								if (j > i && FMath::Abs(A.Mid.Z - B.Mid.Z) < 400.f && Overlap2D(A.Mid, A.Fwd, KindLen[A.Kind] * .5f, KindHalfW[A.Kind], B.Mid, B.Fwd, KindLen[B.Kind] * .5f, KindHalfW[B.Kind]))
								{
									++Pairs;
									if (Pairs <= 4)
									{
										UE_LOG(LogElectro, Display, TEXT("Traffic overlap: lanes %d/%d (next %d) S %.0f/%.0f of %.0f/%.0f, apart %.0f cm, headings %.0f deg, ahead A->B %.0f B->A %.0f, waits %.1f/%.1f, half widths %.0f/%.0f"),
											A.Lane, B.Lane, Next[A.Lane].Contains(B.Lane) ? 1 : (Next[B.Lane].Contains(A.Lane) ? 2 : 0), A.S, B.S, Lanes[A.Lane].Length(), Lanes[B.Lane].Length(),
											FVector::Dist2D(A.Mid, B.Mid), FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(A.Fwd | B.Fwd, -1.f, 1.f))),
											FVector::DotProduct(B.Mid - A.Mid, A.Fwd), FVector::DotProduct(A.Mid - B.Mid, B.Fwd), A.Wait, B.Wait, KindHalfW[A.Kind], KindHalfW[B.Kind]);
									}
								}
							}
						}
					}
				}
			}
		}
		UE_LOG(LogElectro, Display, TEXT("Traffic check: %d cars within 400 m, %d overlapping pairs"), NearCars, Pairs);
	}
	for (int32 k = 0; k < Comps.Num(); ++k)
	{
		if (Xf[k].Num())
		{
			// (not the render state made again every frame: with City Sample's Nanite cars that alone cost 8 ms of the game
			// thread; the instances' new places go to the renderer as an update)
			Comps[k]->BatchUpdateInstancesTransforms(0, Xf[k], true, false, false);
		}
	}
}

// ---------------------------------------------------------------- the crowd

AElectroCrowd::AElectroCrowd()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AElectroCrowd::BeginPlay()
{
	Super::BeginPlay();
	MetaHumanIdle = LoadObject<UAnimationAsset>(nullptr, TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Stand_Idle_Loop.AS_MH_Neutral_Stand_Idle_Loop"));
	MetaHumanRun = LoadObject<UAnimationAsset>(nullptr, TEXT("/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Run_Loop_F.AS_MH_Neutral_Run_Loop_F"));
	if (!ElectroLoadPaths(TEXT("walks"), Walks) || Bodies.Num() == 0)
	{
		return;
	}
	TArray<FElectroPath> Lanes;  // where the cars go, for the wanderers to keep off
	ElectroLoadPaths(TEXT("lanes"), Lanes);
	for (const FElectroPath& L : Lanes)
	{
		for (float S = 0.f; S < L.Length(); S += 200.f)
		{
			FVector P, D;
			L.At(S, P, D);
			Roads.Add(FIntPoint(FMath::FloorToInt(P.X / 500.f), FMath::FloorToInt(P.Y / 500.f)));
		}
		for (int32 k = 0; k + 1 < L.P.Num(); ++k)
		{
			const FVector4f Seg(L.P[k].X, L.P[k].Y, L.P[k + 1].X, L.P[k + 1].Y);
			TSet<FIntPoint, DefaultKeyFuncs<FIntPoint>, TInlineSetAllocator<4>> Cells;
			for (const FVector& Q : {L.P[k], (L.P[k] + L.P[k + 1]) * .5f, L.P[k + 1]})
			{
				Cells.Add(FIntPoint(FMath::FloorToInt(Q.X / 1000.f), FMath::FloorToInt(Q.Y / 1000.f)));
			}
			for (const FIntPoint& Cl : Cells)
			{
				LaneSegs.FindOrAdd(Cl).Add(Seg);
			}
		}
	}
	// U62.9, U62.10: the walks cut where they pass within 2.6 m of a traffic lane (the builder tested its points every
	// 10 m against the pavements: at a junction a walk ran on across the roadway between two of them; 2.0 % of the
	// walks' length, on 1,450 of 10,131). People had stepped out there, turned at each end ("olta atar gibi git gel")
	// and walked by the kerb; the scraps left under 15 m go
	{
		TArray<FElectroPath> Kept;
		int32 Cuts = 0;
		for (const FElectroPath& W : Walks)
		{
			TArray<FVector> Run;
			auto Flush = [&]()
			{
				if (Run.Num() >= 2)
				{
					FElectroPath N;
					N.V = W.V;
					N.P = Run;
					N.Cum.Add(0.f);
					for (int32 k = 1; k < Run.Num(); ++k)
					{
						N.Cum.Add(N.Cum.Last() + FVector::Dist(Run[k - 1], Run[k]));
					}
					if (N.Length() >= 1500.f)
					{
						Kept.Add(MoveTemp(N));
					}
				}
				Run.Reset();
			};
			int32 Next = 1;  // (the walk's own points kept between the samples)
			for (float S = 0.f;; S += 200.f)
			{
				const float Sc = FMath::Min(S, W.Length());
				while (Next < W.P.Num() - 1 && W.Cum[Next] < Sc)
				{
					if (Run.Num())
					{
						Run.Add(W.P[Next]);
					}
					++Next;
				}
				FVector P, D;
				W.At(Sc, P, D);
				if (OnRoad(P, 260.f))  // (2.6 m: the pavements' walks are 2.6-3.5 m from a lane or more; nearer, on the roadway's edge)
				{
					Cuts += Run.Num() > 0;
					Flush();
				}
				else if (Run.Num() == 0 || FVector::DistSquared(Run.Last(), P) > 1.f)
				{
					Run.Add(P);
				}
				if (Sc >= W.Length())
				{
					break;
				}
			}
			Flush();
		}
		UE_LOG(LogTemp, Display, TEXT("Crowd: %d walks, cut %d times where they crossed a roadway: %d walks"), Walks.Num(), Cuts, Kept.Num());
		Walks = MoveTemp(Kept);
	}
	for (int32 i = 0; i < Walks.Num(); ++i)
	{
		const FElectroPath& W = Walks[i];
		for (float S = 0.f; S < W.Length(); S += 2000.f)
		{
			FVector P, D;
			W.At(S, P, D);
			for (int32 k = 0; k < FMath::RoundToInt(W.V); ++k)
			{
				Grid.FindOrAdd(FIntPoint(FMath::FloorToInt(P.X / 10000.f), FMath::FloorToInt(P.Y / 10000.f))).Add(FVector2f(i, S));
			}
		}
	}
	OpenFirst = Walks.Num();
	Walks.AddDefaulted(OpenSlots);
	for (int32 n = 0; n < Count; ++n)
	{
		FWalker W;
		W.Comp = NewObject<USkeletalMeshComponent>(this);
		const int32 B = n % Bodies.Num();
		W.Comp->SetSkeletalMesh(Bodies[B]);
		W.Comp->SetupAttachment(RootComponent);
		W.Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		W.Comp->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		W.Comp->bAffectDistanceFieldLighting = false;
		W.Comp->SetCastShadow(true);
		W.Comp->RegisterComponent();
		W.Comp->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		if (WalkAnims.IsValidIndex(B) && WalkAnims[B])
		{
			W.Comp->PlayAnimation(WalkAnims[B], true);
		}
		W.Body = B;
		if (Faces.Num())
		{
			Dress57(W, B);
		}
		else
		{
			Vary(W.Comp);
		}
		W.V = Rng.FRandRange(85.f, 160.f);  // a stroll to a hurry
		W.Comp->SetPlayRate(W.V / AnimSpeed);
		W.Comp->SetPosition(Rng.FRand());
		W.Frac = Rng.FRand() < .8f ? Rng.FRandRange(0.f, 1.f) : Rng.FRandRange(-.7f, 0.f);  // mostly keeping right, in the walking direction
		W.Comp->SetVisibility(false, true);
		People.Add(W);
	}
	GroundQ = FCollisionQueryParams(TEXT("ElectroCrowd"), true, this);
	for (TActorIterator<AElectroInstances> It(GetWorld()); It; ++It)
	{
		GroundQ.AddIgnoredActor(*It);
	}
	for (TActorIterator<AElectroTraffic> It(GetWorld()); It; ++It)
	{
		GroundQ.AddIgnoredActor(*It);
	}
	// U67: what a walker keeps off: the city and its props (the people had walked through the benches, bins, bollards
	// and parked cars, which the ground's query leaves out); the vehicles that move are kept off by their bodies
	WallQ = FCollisionQueryParams(TEXT("ElectroCrowdWall"), true, this);
	for (TActorIterator<AElectroTraffic> It(GetWorld()); It; ++It)
	{
		WallQ.AddIgnoredActor(*It);
	}
	for (TActorIterator<AElectroFleet> It(GetWorld()); It; ++It)
	{
		WallQ.AddIgnoredActor(*It);
	}
	bOldWalk = FParse::Param(FCommandLine::Get(), TEXT("CrowdOld"));
	// the walks' heights (the street data's) onto the city's ground as built, as the lanes' (AElectroTraffic::Spawn):
	// where the data's was off by more than the feet's trace reaches (60 cm), people sank into the street
	{
		int32 Off = 0;
		FHitResult Hit;
		for (int32 i = 0; i < OpenFirst; ++i)
		{
			FElectroPath& Wk = Walks[i];
			for (int32 k = 0; k < Wk.P.Num(); ++k)
			{
				FVector& P = Wk.P[k];
				const bool bNear = GetWorld()->LineTraceSingleByChannel(Hit, P + FVector(0, 0, 300.f), P - FVector(0, 0, 600.f), ECC_Visibility, GroundQ)
					&& Hit.ImpactPoint.Z < P.Z + 280.f;
				if (bNear || GetWorld()->LineTraceSingleByChannel(Hit, P + FVector(0, 0, 1000.f), P - FVector(0, 0, 600.f), ECC_Visibility, GroundQ))
				{
					Off += FMath::Abs(Hit.ImpactPoint.Z - P.Z) > 20.f;
					P.Z = Hit.ImpactPoint.Z;
				}
				if (k > 0)
				{
					Wk.Cum[k] = Wk.Cum[k - 1] + FVector::Dist(Wk.P[k - 1], P);
				}
			}
		}
		UE_LOG(LogElectro, Display, TEXT("Crowd: walks onto the ground: %d points off by more than 20 cm"), Off);
	}
	FParse::Value(FCommandLine::Get(), TEXT("CrowdNear="), NearCount);  // (for measuring: how many near MetaHumans)
	static const bool bFaceRig = FParse::Param(FCommandLine::Get(), TEXT("CrowdFaceRig"));
	for (int32 n = 0; MetaHumans.Num() > 0 && n < NearCount; ++n)  // the MetaHumans, hidden until someone near wears them
	{
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AActor* A = MetaHumans[n % MetaHumans.Num()] ? GetWorld()->SpawnActor<AActor>(MetaHumans[n % MetaHumans.Num()], FTransform::Identity, P) : nullptr;
		if (!A)
		{
			continue;
		}
		A->SetActorHiddenInGame(true);
		A->SetActorEnableCollision(false);
		FNear Nr;
		Nr.Actor = A;
		Nr.Class = n % MetaHumans.Num();
		TArray<USkeletalMeshComponent*> Skins, FaceOf;
		A->GetComponents(Skins);
		for (USkeletalMeshComponent* K : Skins)
		{
			K->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;  // (hidden until worn: nothing worked out meanwhile)
			if (K->GetFName() == TEXT("Body"))
			{
				Nr.Body = K;
			}
			else if (K->GetFName() == TEXT("Face") && !bFaceRig)  // (the face on the body's pose: no face rig evaluated for a passer-by)
			{
				FaceOf.Add(K);
			}
			else if (PartOf.Num() && K->GetFName() != TEXT("Face"))  // its clothes (as import_crowd.py listed them): recoloured as the walker it becomes
			{
				for (int32 i = 0; i < K->GetNumMaterials(); ++i)
				{
					Nr.Cloth.Add(K->CreateDynamicMaterialInstance(i));
				}
				Nr.Cloth.Add(nullptr);  // (the end of a garment)
			}
		}
		for (USkeletalMeshComponent* F : FaceOf)
		{
			if (Nr.Body)
			{
				F->SetAnimInstanceClass(nullptr);
				F->SetLeaderPoseComponent(Nr.Body);
			}
		}
		FaceOf.Reset();
		if (Nr.Body && MetaHumanWalk)
		{
			Nr.Body->SetAnimationMode(EAnimationMode::AnimationSingleNode);
			Nr.Body->PlayAnimation(MetaHumanWalk, true);
			Nr.Body->SetPosition(Rng.FRand());
		}
		Near.Add(Nr);
	}
	UE_LOG(LogElectro, Display, TEXT("Crowd: %d walks, %d people, %d MetaHumans"), Walks.Num(), People.Num(), Near.Num());
}

void AElectroCrowd::Vary(USkeletalMeshComponent* Comp)
{
	// each person their own: skin as in Turkey (fair to olive and light brown), hair mostly black or dark brown, some grey,
	// and most clothes recoloured from what people in Istanbul wear (dark coats and jeans, greys, beige, navy, some
	// colour); 0.93-1.07 of the model's height
	// (linear, as the glTF factor: the model's own 0.62 0.42 0.24; an earlier 0.9 0.7 0.6 came out nearly white)
	static const FLinearColor Skins[] = {{.8f, .56f, .42f}, {.7f, .47f, .33f}, {.62f, .42f, .27f}, {.55f, .35f, .22f}, {.46f, .28f, .17f}};
	static const FLinearColor Hairs[] = {{.02f, .015f, .01f}, {.03f, .02f, .012f}, {.06f, .035f, .02f}, {.12f, .07f, .035f}, {.25f, .15f, .07f}, {.35f, .35f, .35f}};
	static const FLinearColor Clothes[] = {{.02f, .02f, .025f}, {.05f, .05f, .06f}, {.12f, .12f, .13f}, {.3f, .3f, .3f}, {.55f, .55f, .53f}, {.03f, .05f, .12f},
		{.06f, .1f, .25f}, {.35f, .27f, .17f}, {.5f, .42f, .3f}, {.18f, .09f, .05f}, {.28f, .03f, .03f}, {.05f, .15f, .08f}, {.6f, .45f, .1f},
		{.7f, .7f, .68f}, {.15f, .2f, .3f}, {.4f, .1f, .2f}};
	const FLinearColor Skin = Skins[Rng.RandRange(0, UE_ARRAY_COUNT(Skins) - 1)];
	const FLinearColor Hair = Hairs[Rng.RandRange(0, UE_ARRAY_COUNT(Hairs) - 1)];
	const TArray<FName> Slots = Comp->GetMaterialSlotNames();
	for (int32 i = 0; i < Slots.Num(); ++i)
	{
		const FString N = Slots[i].ToString();
		FLinearColor C;
		if (N.Contains(TEXT("Eye")) && !N.Contains(TEXT("brow")))
		{
			continue;
		}
		else if (N.Contains(TEXT("Skin")))
		{
			C = N.Contains(TEXT("Dark")) ? Skin * .8f : Skin;
		}
		else if (N.Contains(TEXT("Hair")) || N.Contains(TEXT("brow")) || N.Contains(TEXT("Moustache")) || N.Contains(TEXT("Beard")))
		{
			C = Hair;
		}
		else if (Rng.FRand() < .8f)
		{
			C = Clothes[Rng.RandRange(0, UE_ARRAY_COUNT(Clothes) - 1)];
		}
		else
		{
			continue;
		}
		UMaterialInstanceDynamic* MID = Comp->CreateDynamicMaterialInstance(i);
		if (!MID)
		{
			continue;
		}
		TArray<FMaterialParameterInfo> Infos;
		TArray<FGuid> Ids;
		MID->GetAllVectorParameterInfo(Infos, Ids);
		for (const FMaterialParameterInfo& Info : Infos)  // the glTF importer's base colour (factor)
		{
			const FString P = Info.Name.ToString();
			if (P.Contains(TEXT("BaseColor")) || P.Contains(TEXT("Base Color")) || P == TEXT("Color"))
			{
				MID->SetVectorParameterValue(Info.Name, C);
			}
		}
	}
	Comp->SetRelativeScale3D(FVector(Rng.FRandRange(.93f, 1.07f)));
}

void AElectroCrowd::Dress57(FWalker& W, int32 B)
{
	USkeletalMeshComponent* Comp = W.Comp;
	// what people in Istanbul wear in autumn: black, charcoal, greys, navy, denim, camel and beige, brown, olive,
	// burgundy, a few in colour; linear values
	static const FLinearColor Cloths[] = {{.012f, .012f, .014f}, {.03f, .03f, .035f}, {.08f, .08f, .085f}, {.2f, .2f, .2f}, {.45f, .45f, .44f},
		{.015f, .02f, .05f}, {.03f, .05f, .12f}, {.06f, .09f, .17f}, {.32f, .22f, .12f}, {.5f, .4f, .26f}, {.12f, .06f, .03f}, {.07f, .08f, .04f},
		{.18f, .03f, .035f}, {.6f, .58f, .55f}, {.25f, .05f, .02f}, {.03f, .1f, .09f}};
	static const FLinearColor Denim[] = {{.05f, .08f, .15f}, {.08f, .12f, .22f}, {.12f, .17f, .28f}, {.02f, .02f, .025f}, {.1f, .1f, .11f}};
	const int32 Build = BodyBuild.IsValidIndex(B) ? BodyBuild[B] : 0;
	const bool bWoman = Build >= 2;
	auto Pick = [](const auto& A, FRandomStream& R) { return A[R.RandRange(0, UE_ARRAY_COUNT(A) - 1)]; };
	// skin: the head's own a shade warmer (olive) and up to a little darker; the same on the face and the body
	const float Dark = Rng.FRandRange(.8f, 1.f);
	const FLinearColor Skin(Dark, Dark * Rng.FRandRange(.9f, .96f), Dark * Rng.FRandRange(.78f, .88f));
	auto Tint = [&](UMeshComponent* M)
	{
		for (int32 i = 0; i < M->GetNumMaterials(); ++i)
		{
			const UMaterialInterface* Mat = M->GetMaterial(i);
			if (Mat && (Mat->GetName().Contains(TEXT("Body")) || Mat->GetName().Contains(TEXT("Skin"))))
			{
				if (UMaterialInstanceDynamic* D = M->CreateDynamicMaterialInstance(i))
				{
					D->SetVectorParameterValue(TEXT("Basecolor Global Multiply Post-Bake"), Skin);
				}
			}
		}
	};
	if (!PartOf.Num())
	{
		Tint(Comp);
	}
	static const bool bPartShadows = FParse::Param(FCommandLine::Get(), TEXT("CrowdPartShadows"));
	auto Part = [&](USkeletalMesh* Mesh) -> USkeletalMeshComponent*
	{
		if (!Mesh)
		{
			return nullptr;
		}
		USkeletalMeshComponent* P = NewObject<USkeletalMeshComponent>(this);
		P->SetSkeletalMesh(Mesh);
		P->SetupAttachment(Comp);
		P->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		P->bAffectDistanceFieldLighting = false;
		P->bUseBoundsFromLeaderPoseComponent = true;  // (the body's bounds: none worked out per garment)
		// (a new skeletal mesh component refreshes its bones every frame, seen or not: ~900 garments and faces a frame on
		// the people out of sight; Unreal Insights, Divanyolu)
		P->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
		P->SetCastShadow(!PartOf.Num() || bPartShadows);  // (the body's shadow stands for the clothes' and the face's)
		P->RegisterComponent();
		P->SetLeaderPoseComponent(Comp);
		return P;
	};
	if (PartOf.Num())  // our own people: their face, their clothes in colours of the walker's own, their hair from afar
	{
		Part(Faces.IsValidIndex(B) ? Faces[B].Get() : nullptr);
		for (int32 k = 0; k < PersonParts.Num(); ++k)
		{
			if (!PartOf.IsValidIndex(k) || PartOf[k] != B)
			{
				continue;
			}
			USkeletalMeshComponent* P = Part(PersonParts[k]);
			if (!P)
			{
				continue;
			}
			const bool bJeans = PersonParts[k]->GetPathName().Contains(TEXT("Outfits")) && P->GetMaterial(0) && P->GetMaterial(0)->GetName().Contains(TEXT("Jeans"));
			const FLinearColor A = bJeans && Rng.FRand() < .8f ? Pick(Denim, Rng) : Pick(Cloths, Rng), Bc = Pick(Cloths, Rng);
			W.Colours.Add(A);
			W.Colours.Add(Bc);
			for (int32 i = 0; i < P->GetNumMaterials(); ++i)
			{
				if (UMaterialInstanceDynamic* D = P->CreateDynamicMaterialInstance(i))
				{
					D->SetVectorParameterValue(TEXT("diffuse_color_1"), A);
					D->SetVectorParameterValue(TEXT("diffuse_color_2"), Bc);
				}
			}
		}
		// (the helmet is in its own MetaHuman's space: placed by that body's own head, whatever its height)
		static TMap<int32, FTransform> HeadRefs;
		const int32 Ref = B;
		if (!HeadRefs.Contains(Ref) && Bodies.IsValidIndex(B) && Bodies[B])
		{
			const FReferenceSkeleton& RS = Bodies[B]->GetRefSkeleton();
			FTransform T = FTransform::Identity;
			for (int32 i = RS.FindBoneIndex(TEXT("head")); i != INDEX_NONE; i = RS.GetParentIndex(i))
			{
				T = T * RS.GetRefBonePose()[i];
			}
			HeadRefs.Add(Ref, T);
		}
		for (int32 k = 0; k < PersonHair.Num(); ++k)
		{
			if (!HairOf.IsValidIndex(k) || HairOf[k] != B || !PersonHair[k])
			{
				continue;
			}
			UStaticMeshComponent* H = NewObject<UStaticMeshComponent>(this);
			H->SetStaticMesh(PersonHair[k]);
			H->SetupAttachment(Comp, HeadRefs.Contains(Ref) ? FName(TEXT("head")) : NAME_None);
			H->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			H->bAffectDistanceFieldLighting = false;
			H->SetCastShadow(bPartShadows);
			H->RegisterComponent();
			if (HeadRefs.Contains(Ref))
			{
				H->SetRelativeTransform(HeadRefs[Ref].Inverse());
			}
			if (PersonHairMaterial.IsValidIndex(k) && PersonHairMaterial[k])
			{
				for (int32 i = 0; i < H->GetNumMaterials(); ++i)
				{
					H->SetMaterial(i, PersonHairMaterial[k]);
				}
			}
		}
		return;
	}
	if (USkeletalMeshComponent* F = Part(Faces.IsValidIndex(B) ? Faces[B].Get() : nullptr))
	{
		Tint(F);
	}
	// clothes: an item of each that has this build (its Chaos cloth for this fit, skinned on the body's pose, not
	// simulated), two colours each (jeans mostly denim)
	for (const TArray<TObjectPtr<UObject>>* Set : {&Tops, &Bottoms, &Shoes})
	{
		const int32 Items = Set->Num() / 4;
		for (int32 Try = 0; Try < 8 && Items > 0; ++Try)
		{
			UChaosClothAssetBase* M = Cast<UChaosClothAssetBase>((*Set)[Rng.RandRange(0, Items - 1) * 4 + Build].Get());
			if (!M)
			{
				continue;
			}
			UChaosClothComponent* P = NewObject<UChaosClothComponent>(this);
			P->SetAsset(M);
			P->SetEnableSimulation(false);
			P->SetBindToLeaderComponent(true);
			P->SetupAttachment(Comp);
			P->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			P->bAffectDistanceFieldLighting = false;
			P->RegisterComponent();
			P->SetLeaderPoseComponent(Comp);
			const bool bJeans = M->GetPathName().Contains(TEXT("Jeans"));
			for (int32 i = 0; i < P->GetNumMaterials(); ++i)
			{
				if (UMaterialInstanceDynamic* D = P->CreateDynamicMaterialInstance(i))
				{
					D->SetVectorParameterValue(TEXT("diffuse_color_1"), bJeans && Rng.FRand() < .8f ? Pick(Denim, Rng) : Pick(Cloths, Rng));
					D->SetVectorParameterValue(TEXT("diffuse_color_2"), Pick(Cloths, Rng));
				}
			}
			break;
		}
	}
	// hair (cards, on the head bone where the grooms' own body has its head) and for some men a beard or a moustache
	static TMap<int32, FTransform> HeadOf;  // the grooms' bodies' head in their reference pose (component space)
	const int32 Ref = bWoman ? 1 : 0;
	if (!HeadOf.Contains(Ref) && HairRef.IsValidIndex(Ref) && HairRef[Ref])
	{
		const FReferenceSkeleton& RS = HairRef[Ref]->GetRefSkeleton();
		FTransform T = FTransform::Identity;
		for (int32 i = RS.FindBoneIndex(TEXT("head")); i != INDEX_NONE; i = RS.GetParentIndex(i))
		{
			T = T * RS.GetRefBonePose()[i];
		}
		HeadOf.Add(Ref, T);
	}
	auto Groom = [&](int32 Sex, float Melanin, float Redness)
	{
		TArray<int32> Ok;
		for (int32 i = 0; i < HairCards.Num(); ++i)
		{
			if (HairSex.IsValidIndex(i) && HairSex[i] == Sex && HairCards[i])
			{
				Ok.Add(i);
			}
		}
		static int32 Said = 0;
		if (Said++ < 3)
		{
			UE_LOG(LogElectro, Display, TEXT("Crowd hair: sex %d, %d styles of %d, head ref %s, material %s"), Sex, Ok.Num(), HairCards.Num(),
				HeadOf.Contains(Ref) ? *HeadOf[Ref].GetLocation().ToString() : TEXT("none"), HairMaterial ? *HairMaterial->GetName() : TEXT("none"));
		}
		if (!Ok.Num() || !HeadOf.Contains(Ref))
		{
			return;
		}
		const int32 h = Ok[Rng.RandRange(0, Ok.Num() - 1)];
		UStaticMeshComponent* H = NewObject<UStaticMeshComponent>(this);
		H->SetStaticMesh(HairCards[h]);
		H->SetupAttachment(Comp, TEXT("head"));
		H->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		H->bAffectDistanceFieldLighting = false;
		H->SetCastShadow(false);
		H->RegisterComponent();
		H->SetRelativeTransform(HeadOf[Ref].Inverse());
		if (HairMaterial)
		{
			UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(HairMaterial, H);
			if (HairAttribute.IsValidIndex(h) && HairAttribute[h])
			{
				D->SetTextureParameterValue(TEXT("Coverage-Depth-Seed"), HairAttribute[h]);
			}
			if (HairTangent.IsValidIndex(h) && HairTangent[h])
			{
				D->SetTextureParameterValue(TEXT("Tangent-CoordU"), HairTangent[h]);
			}
			D->SetScalarParameterValue(TEXT("Melanin"), Melanin);
			D->SetScalarParameterValue(TEXT("Redness"), Redness);
			for (int32 i = 0; i < H->GetNumMaterials(); ++i)
			{
				H->SetMaterial(i, D);
			}
		}
	};
	// hair mostly black or dark brown, some brown, a few lighter; a man's beard the same
	const float Melanin = Rng.FRand() < .75f ? Rng.FRandRange(.8f, 1.f) : Rng.FRandRange(.55f, .8f);
	const float Redness = Rng.FRandRange(.1f, .3f);
	Groom(Ref, Melanin, Redness);
	if (!bWoman && Rng.FRand() < .45f)
	{
		Groom(2, Melanin, Redness);
	}
	Comp->SetRelativeScale3D(FVector(Rng.FRandRange(.97f, 1.03f)));
}

bool AElectroCrowd::Respawn(FWalker& W, const FVector& Cam)
{
	// two in five across the open places the walks do not reach (squares, forecourts), if one is found
	if (Rng.FRand() < .4f && Wander(W, Cam))
	{
		return true;
	}
	// a quarter of them with company: beside or just behind someone already walking (30 m off the camera or more), at
	// their pace
	if (Rng.FRand() < .25f)
	{
		for (int32 Try = 0; Try < 5; ++Try)
		{
			const FWalker& O = People[Rng.RandRange(0, People.Num() - 1)];
			const float D = O.Comp->GetVisibleFlag() ? FVector::Dist2D(O.Comp->GetComponentLocation(), Cam) : 0.f;
			if (&O != &W && D > 3000.f && D < Radius)
			{
				W.Walk = O.Walk;
				W.S = O.S - O.Dir * Rng.FRandRange(-40.f, 110.f);
				W.Dir = O.Dir;
				W.V = O.V;
				W.Frac = FMath::Clamp(O.Frac + (Rng.FRand() < .5f ? -.3f : .3f), -1.f, 1.f);
				W.Comp->SetPlayRate(W.V / AnimSpeed);
				return true;
			}
		}
	}
	for (int32 Try = 0; Try < 12; ++Try)  // a random cell within the circle, a random sample in it
	{
		const FVector2D Off = FVector2D(Rng.FRandRange(-1.f, 1.f), Rng.FRandRange(-1.f, 1.f)) * Radius;
		const FIntPoint C(FMath::FloorToInt((Cam.X + Off.X) / 10000.f), FMath::FloorToInt((Cam.Y + Off.Y) / 10000.f));
		if (const TArray<FVector2f>* L = Grid.Find(C))
		{
			const FVector2f& Pick = (*L)[Rng.RandRange(0, L->Num() - 1)];
			const float S = Pick.Y + Rng.FRandRange(0.f, 2000.f);
			FVector P, D;
			Walks[int32(Pick.X)].At(S, P, D);
			static TWeakObjectPtr<AElectroFleet> Fleet;  // not on a van's route (where the walks cross a street)
			if (!Fleet.IsValid())
			{
				TActorIterator<AElectroFleet> It(GetWorld());
				Fleet = It ? *It : nullptr;
			}
			if ((Fleet.IsValid() && Fleet->RouteCells().Contains(AElectroFleet::RouteCell(P))) || OnRoad(P))
			{
				continue;
			}
			bool bFree = true;  // not within 3 m of anyone already walking: no rows, no clumps
			for (const FWalker& O : People)
			{
				if (O.Comp->GetVisibleFlag() && FVector::DistSquared2D(O.Comp->GetComponentLocation(), P) < 300.f * 300.f)
				{
					bFree = false;
					break;
				}
			}
			if (!bFree)
			{
				continue;
			}
			W.Walk = int32(Pick.X);
			W.S = S;
			W.Dir = Rng.FRand() < .5f ? 1.f : -1.f;
			return true;
		}
	}
	return false;
}

bool AElectroCrowd::Wander(FWalker& W, const FVector& Cam)
{
	// a free slot (nobody on it now)
	int32 Slot = -1;
	for (int32 k = OpenFirst; k < Walks.Num() && Slot < 0; ++k)
	{
		Slot = k;
		for (const FWalker& O : People)
		{
			if (O.Walk == k && O.Comp->GetVisibleFlag() && &O != &W)
			{
				Slot = -1;
				break;
			}
		}
	}
	if (Slot < 0)
	{
		return false;
	}
	auto ByRoad = [&](const FVector& P)  // a traffic lane within about 5-10 m
	{
		const FIntPoint C(FMath::FloorToInt(P.X / 500.f), FMath::FloorToInt(P.Y / 500.f));
		for (int32 dx = -1; dx <= 1; ++dx)
		{
			for (int32 dy = -1; dy <= 1; ++dy)
			{
				if (Roads.Contains(C + FIntPoint(dx, dy)))
				{
					return true;
				}
			}
		}
		return false;
	};
	FHitResult Hit;
	for (int32 Try = 0; Try < 12; ++Try)
	{
		// a place within the circle at street level (a walk in its 100 m cell gives the level), open to the sky (not in a
		// building or under an arcade), off the roads
		const FVector2D Off = FVector2D(Rng.FRandRange(-1.f, 1.f), Rng.FRandRange(-1.f, 1.f)) * Radius;
		const FIntPoint C(FMath::FloorToInt((Cam.X + Off.X) / 10000.f), FMath::FloorToInt((Cam.Y + Off.Y) / 10000.f));
		const TArray<FVector2f>* L = Grid.Find(C);
		if (!L)
		{
			continue;
		}
		const FVector2f& Ref = (*L)[Rng.RandRange(0, L->Num() - 1)];
		FVector R, D;
		Walks[int32(Ref.X)].At(Ref.Y, R, D);
		FVector A(Cam.X + Off.X, Cam.Y + Off.Y, R.Z);
		if (ByRoad(A) || !GetWorld()->LineTraceSingleByChannel(Hit, A + FVector(0, 0, 300.f), A - FVector(0, 0, 400.f), ECC_Visibility, GroundQ))
		{
			continue;
		}
		A.Z = Hit.ImpactPoint.Z;
		if (A.Z < 250.f || GetWorld()->LineTraceSingleByChannel(Hit, A + FVector(0, 0, 50.f), A + FVector(0, 0, 2000.f), ECC_Visibility, GroundQ))  // (not the sea: its plane 1.2 m up)
		{
			continue;
		}
		// 30 m on, a way of its own: no wall at knee height, the ground level (a kerb at most, and a gentle slope), off
		// the roads all along
		const FVector Dir = FRotator(0.f, Rng.FRandRange(0.f, 360.f), 0.f).Vector();
		const float Len = 3000.f;
		if (GetWorld()->LineTraceSingleByChannel(Hit, A + FVector(0, 0, 60.f), A + Dir * Len + FVector(0, 0, 60.f), ECC_Visibility, GroundQ))
		{
			continue;
		}
		bool bGood = true;
		float Z = A.Z;
		for (float S = 150.f; S <= Len && bGood; S += 150.f)  // (U62.10: every 1.5 m, no kerb on the way: 8 cm at most)
		{
			const FVector P = A + Dir * S;
			bGood = !ByRoad(P) && GetWorld()->LineTraceSingleByChannel(Hit, FVector(P.X, P.Y, Z + 60.f), FVector(P.X, P.Y, Z - 120.f), ECC_Visibility, GroundQ)
				&& FMath::Abs(Hit.ImpactPoint.Z - Z) < 8.f && Hit.ImpactPoint.Z > 250.f;
			Z = Hit.ImpactPoint.Z;
		}
		if (!bGood)
		{
			continue;
		}
		FElectroPath& Path = Walks[Slot];
		Path.P = {A, FVector(A.X + Dir.X * Len, A.Y + Dir.Y * Len, Z)};
		Path.Cum = {0.f, FVector::Dist(Path.P[0], Path.P[1])};
		Path.V = 1.f;
		W.Walk = Slot;
		W.S = Rng.FRandRange(0.f, Len * .3f);
		W.Dir = 1.f;
		return true;
	}
	return false;
}

bool AElectroCrowd::OnRoad(const FVector& P, float Reach) const
{
	const FIntPoint C(FMath::FloorToInt(P.X / 1000.f), FMath::FloorToInt(P.Y / 1000.f));
	const FVector2D Q(P);
	for (int32 dx = -1; dx <= 1; ++dx)
	{
		for (int32 dy = -1; dy <= 1; ++dy)
		{
			if (const TArray<FVector4f>* L = LaneSegs.Find(C + FIntPoint(dx, dy)))
			{
				for (const FVector4f& S : *L)
				{
					if (FVector2D::DistSquared(Q, FMath::ClosestPointOnSegment2D(Q, FVector2D(S.X, S.Y), FVector2D(S.Z, S.W))) < Reach * Reach)
					{
						return true;
					}
				}
			}
		}
	}
	return false;
}

void AElectroCrowd::TurnBack(FWalker& W)
{
	// what is across its walk is measured to its right: all of it the other way round, so it turns where it is (it had
	// jumped to the other side of its walk, twice as far as it was off its line)
	W.Dir = -W.Dir;
	W.Side = -W.Side;
	W.Aside = -W.Aside;
	W.FleeAside = -W.FleeAside;
	W.OffNow = -W.OffNow;
	W.Frac = -W.Frac;
	W.Dodge = -W.Dodge;
	Swap(W.RoomR, W.RoomL);
}

void AElectroCrowd::Constrain(FWalker& W, const FVector& Pos, const FVector& Dir, FVector& At)
{
	// U67: never inside a vehicle: out of each body grown by 35 cm, the short way, along its walk (its distance along it)
	// and across it (its place across), so it stays there ("hiçbir yaya hiçbir aracın içinden geçememeli")
	const FVector Right = FVector(-Dir.Y, Dir.X, 0).GetSafeNormal();
	for (int32 Pass = 0; Pass < 2; ++Pass)
	{
		for (const FElectroBody& Bd : NearBodies)
		{
			const FVector2D F2(Bd.Fwd.X, Bd.Fwd.Y), R2(-Bd.Fwd.Y, Bd.Fwd.X);
			const FVector2D Q = FVector2D(At) - FVector2D(Bd.Mid);
			const float A = FVector2D::DotProduct(Q, F2), B = FVector2D::DotProduct(Q, R2);
			const float HL = Bd.HalfLen + 35.f, HW = Bd.HalfW + 35.f;
			if (FMath::Abs(A) >= HL || FMath::Abs(B) >= HW)
			{
				continue;
			}
			const float PA = HL - FMath::Abs(A), PB = HW - FMath::Abs(B);
			const FVector2D Push = PA < PB ? F2 * (FMath::Sign(A == 0.f ? 1.f : A) * PA) : R2 * (FMath::Sign(B == 0.f ? 1.f : B) * PB);
			const FVector P3(Push.X, Push.Y, 0.f);
			W.S += FVector::DotProduct(P3, Dir) * W.Dir;  // (Dir is the walk's way times W.Dir)
			const float dOff = FVector::DotProduct(P3, Right);
			W.OffNow += dOff;
			W.Aside += dOff;
			At += P3;
		}
	}
	(void)Pos;
}

void AElectroCrowd::Stats(float Dt)
{
	// U67, -CrowdStats: within 40 m of the camera, every half second: people closer than 45 cm to another, inside a
	// vehicle's body, or in a prop (15 cm round the knee); every frame: how much the feet slide (|real pace - the
	// animation's| plus the pace across the facing, cm/s); turning back, and turning back again within 10 s
	static float CheckIn = 0.f, LogIn = 10.f, Frames = 0.f, SlideSum = 0.f, Checks = 0.f;
	static int32 PP = 0, PV = 0, PO = 0, Flips = 0, Short = 0, Seen = 0;
	const float Now = GetWorld()->GetTimeSeconds();
	CheckIn -= Dt;
	LogIn -= Dt;
	const bool bCheck = CheckIn <= 0.f;
	if (bCheck)
	{
		CheckIn = .5f;
		Checks += 1.f;
	}
	TArray<FVector> Near3;
	for (FWalker& W : People)
	{
		if (!W.Comp->GetVisibleFlag() || W.bSnap)
		{
			W.LastDir = W.Dir;
			continue;
		}
		const FVector L = W.Comp->GetComponentLocation();
		if (FVector::DistSquared2D(L, CamAt) > 4000.f * 4000.f)
		{
			W.LastDir = W.Dir;
			continue;
		}
		if (W.Dir != W.LastDir)
		{
			++Flips;
			Short += Now - W.LastFlip < 10.f;
			W.LastFlip = Now;
			W.LastDir = W.Dir;
		}
		const float FaceYaw = FMath::DegreesToRadians(W.Comp->GetComponentRotation().Yaw - MeshYaw);
		const FVector2f Face(FMath::Cos(FaceYaw), FMath::Sin(FaceYaw)), Side(-Face.Y, Face.X);
		const float Anim = W.Comp->GetPlayRate() * AnimSpeed;
		SlideSum += FMath::Abs(FVector2f::DotProduct(W.VelNow, Face) - Anim) + FMath::Abs(FVector2f::DotProduct(W.VelNow, Side));
		Frames += 1.f;
		if (bCheck)
		{
			++Seen;
			for (const FVector& O : Near3)
			{
				PP += FVector::DistSquared2D(O, L) < 45.f * 45.f && FMath::Abs(O.Z - L.Z) < 150.f;
			}
			Near3.Add(L);
			for (const FElectroBody& Bd : NearBodies)
			{
				const FVector2D Q = FVector2D(L) - FVector2D(Bd.Mid), F2(Bd.Fwd.X, Bd.Fwd.Y), R2(-Bd.Fwd.Y, Bd.Fwd.X);
				PV += FMath::Abs(FVector2D::DotProduct(Q, F2)) < Bd.HalfLen && FMath::Abs(FVector2D::DotProduct(Q, R2)) < Bd.HalfW;
			}
			PO += GetWorld()->OverlapAnyTestByChannel(L + FVector(0, 0, 70.f), FQuat::Identity, ECC_Visibility, FCollisionShape::MakeSphere(15.f), WallQ);
		}
	}
	if (LogIn <= 0.f)
	{
		UE_LOG(LogElectro, Display, TEXT("CrowdStats%s: %.1f people near on average; per check: %.2f too close to another, %.2f inside a vehicle, %.2f in a prop; feet slide %.1f cm/s; turned back %d times, %d of them within 10 s of the last"),
			bOldWalk ? TEXT(" (old)") : TEXT(""), Checks > 0.f ? Seen / Checks : 0.f, Checks > 0.f ? PP / Checks : 0.f, Checks > 0.f ? PV / Checks : 0.f,
			Checks > 0.f ? PO / Checks : 0.f, Frames > 0.f ? SlideSum / Frames : 0.f, Flips, Short);
		LogIn = 10.f;
		Frames = SlideSum = Checks = 0.f;
		PP = PV = PO = Flips = Short = Seen = 0;
	}
}

void AElectroCrowd::Place(FWalker& W)
{
	FVector Pos, Dir;
	Walks[W.Walk].At(W.S, Pos, Dir);
	Dir *= W.Dir;
	const FVector Right = FVector(-Dir.Y, Dir.X, 0).GetSafeNormal();  // UE's y is south: (-y, x) is the right
	W.TraceIn -= StepDt;
	const bool bTrace = W.TraceIn <= 0.f || W.bSnap;
	FHitResult Hit;
	if (bTrace)
	{
		// the width to spread over, about every half second each: from the walk's ground out right and left, every step
		// of the way a wall at knee height (stop 35 cm short) or the ground off its level by more than a kerb (12 cm, and
		// the slope across: stop at the last good step), up to 5 m. A pavement keeps them on it, a square or a wide
		// pedestrian street lets them spread over it
		float Line = Pos.Z + W.Want;
		if (GetWorld()->LineTraceSingleByChannel(Hit, Pos + FVector(0, 0, W.bSnap ? 120.f : W.Want + 60.f), Pos - FVector(0, 0, 400.f), ECC_Visibility, GroundQ))
		{
			Line = Hit.ImpactPoint.Z;
		}
		// (and never onto the roadway: a traffic lane within 2.3 m)
		// (U62.10: each step's ground against the step before, 40 cm on: a kerb, 15 cm, is a step of its own. Against
		// the walk's line alone, its allowance for a slope, 12 cm and 4 % of the way out, let them down off the pavement
		// beyond 75 cm, through the kerb's stone, onto the roadway: "kaldırım içinden geçiyor")
		auto Free = [&](const FVector& Out)
		{
			const FVector Knee(Pos.X, Pos.Y, Line + 60.f);
			float Last = 0.f, LastZ = Line;
			for (const float D : {40.f, 80.f, 120.f, 160.f, 200.f, 260.f, 320.f, 400.f, 500.f})
			{
				if (GetWorld()->LineTraceSingleByChannel(Hit, Knee + Out * Last, Knee + Out * D, ECC_Visibility, bOldWalk ? GroundQ : WallQ))
				{
					return FMath::Max(Last + Hit.Distance - 35.f, 0.f);
				}
				const FVector B = Knee + Out * D;
				if (!GetWorld()->LineTraceSingleByChannel(Hit, B, B - FVector(0, 0, 180.f), ECC_Visibility, GroundQ)
					|| FMath::Abs(Hit.ImpactPoint.Z - LastZ) > 7.f || FMath::Abs(Hit.ImpactPoint.Z - Line) > 12.f + .04f * D || OnRoad(B))
				{
					return FMath::Max(Last - 20.f, 0.f);  // (and a step back from the edge)
				}
				LastZ = Hit.ImpactPoint.Z;
				Last = D;
			}
			return Last;
		};
		W.RoomR = Free(Right);
		W.RoomL = Free(-Right);
	}
	// its own place across the width (eased as the width changes), pushed aside by whoever comes near; never past a wall
	// or the edge
	const float Keep = W.Frac >= 0.f ? W.Frac * W.RoomR : W.Frac * W.RoomL;
	if (W.EscT <= 0.f && W.Flee <= 0.f)  // (getting out of the van's way, or waiting: where it went)
	{
		W.Side = W.bSnap ? Keep : FMath::FInterpTo(W.Side, Keep, StepDt, 1.5f);
	}
	// (moving there at up to 2.5 m/s: the room is traced anew every half second and changes at once, a lamp post or a
	// kerb's corner passed; clamped at once it had jumped up to 2 m in a frame)
	// U67: an obstacle ahead on its own line (a prop, a vehicle's body): it steps round it, to the side it is not on,
	// or the side with the room; probed about every 0.12 s near the camera
	if (!bOldWalk)
	{
		W.ObT = FMath::Max(W.ObT - StepDt, 0.f);
		W.ProbeIn -= StepDt;
		if (W.ProbeIn <= 0.f && W.EscT <= 0.f && FVector::DistSquared2D(Pos, CamAt) < 6000.f * 6000.f)
		{
			W.ProbeIn = .12f;
			W.ObDist = 1e9f;
			const FVector Here = Pos + Right * W.OffNow;
			const float Len = 90.f + FMath::Max(W.PaceNow, 0.f) * .9f;
			float Lat = 0.f;  // (where the obstacle is across its way: + right)
			FHitResult PHit;
			const FVector Knee = Here + FVector(0, 0, W.Lift + 60.f);
			if (GetWorld()->SweepSingleByChannel(PHit, Knee, Knee + Dir * Len, FQuat::Identity, ECC_Visibility, FCollisionShape::MakeSphere(25.f), WallQ)
				&& PHit.ImpactNormal.Z < .7f)  // (not a kerb's top or a ramp)
			{
				W.ObDist = PHit.Distance;
				Lat = FVector::DotProduct(PHit.ImpactPoint - Here, Right);
			}
			for (const FElectroBody& Bd : NearBodies)  // (the vehicles: the walker's line against the body grown by 40 cm)
			{
				const FVector2D F2(Bd.Fwd.X, Bd.Fwd.Y), R2(-Bd.Fwd.Y, Bd.Fwd.X);
				for (float D = 0.f; D <= Len; D += 20.f)
				{
					const FVector2D Q = FVector2D(Here + Dir * D) - FVector2D(Bd.Mid);
					if (FMath::Abs(FVector2D::DotProduct(Q, F2)) < Bd.HalfLen + 40.f && FMath::Abs(FVector2D::DotProduct(Q, R2)) < Bd.HalfW + 40.f)
					{
						if (D < W.ObDist)
						{
							W.ObDist = D;
							Lat = FVector::DotProduct(Bd.Mid - Here, Right);
						}
						break;
					}
				}
			}
			if (W.ObDist < 1e8f)
			{
				const float RoomRight = W.RoomR - W.OffNow, RoomLeft = W.RoomL + W.OffNow;
				float Sg = W.ObWant != 0.f ? FMath::Sign(W.ObWant) : (FMath::Abs(Lat) > 15.f ? -FMath::Sign(Lat) : (RoomRight >= RoomLeft ? 1.f : -1.f));
				if ((Sg > 0.f ? RoomRight : RoomLeft) < 50.f && (Sg > 0.f ? RoomLeft : RoomRight) > 50.f)
				{
					Sg = -Sg;  // (no room that side: the other)
				}
				W.ObWant = Sg * FMath::Min(FMath::Abs(W.ObWant) + 40.f, 220.f);
				W.ObT = 1.5f;
			}
		}
		if (W.ObT <= 0.f)
		{
			W.ObWant = 0.f;
			W.ObDist = 1e9f;
		}
		W.ObAside = W.bSnap ? W.ObWant : FMath::FInterpConstantTo(W.ObAside, W.ObWant, StepDt, 110.f);
	}
	// (U67: across at most 1.2 m/s, a side step's pace: at 2.5 m/s it had slid sideways)
	const float Off = FMath::Clamp(W.Side + W.Aside + (bOldWalk ? 0.f : W.ObAside), -W.RoomL, W.RoomR);
	W.OffNow = W.bSnap || W.EscT > 0.f ? Off : FMath::FInterpConstantTo(W.OffNow, Off, StepDt, bOldWalk ? 250.f : 120.f);
	FVector At = Pos + Right * W.OffNow;
	if (!bOldWalk)
	{
		Constrain(W, Pos, Dir, At);
	}
	// the walk's line runs straight between its points, the ground does not (a hump, the kerb's slope): the feet on the
	// city's triangles, traced from 60 cm over the feet (a kerb or a step up, not an awning or a balcony over the head;
	// from 1.2 m over the line when just placed) to 4 m under, eased (no step)
	// (near the camera, 40 m, every frame: between the half-second traces the walk's line and the ground part on a slope)
	if (bTrace || FVector::DistSquared2D(At, CamAt) < 4000.f * 4000.f)
	{
		const float Up = W.bSnap ? 120.f : W.Lift + 60.f;
		if (GetWorld()->LineTraceSingleByChannel(Hit, At + FVector(0, 0, Up), At - FVector(0, 0, 400.f), ECC_Visibility, GroundQ))
		{
			W.Want = Hit.ImpactPoint.Z - At.Z;
		}
	}
	if (bTrace)
	{
		W.TraceIn = Rng.FRandRange(.35f, .6f);
	}
	W.Lift = W.bSnap ? W.Want : FMath::FInterpTo(W.Lift, W.Want, StepDt, 8.f);
	W.bSnap = false;
	// U67: how fast it really moves (eased over about a tenth of a second): its feet's pace and its facing follow it
	const bool bWasLast = W.bLast;
	if (W.bLast && StepDt > 0.f)
	{
		const FVector2f V((At.X - W.LastAt.X) / StepDt, (At.Y - W.LastAt.Y) / StepDt);
		if (V.Size() < 700.f)  // (more: a jump, a new place)
		{
			W.VelNow += (V - W.VelNow) * (1.f - FMath::Exp(-StepDt * 10.f));
		}
	}
	else
	{
		W.VelNow = FVector2f(Dir.X, Dir.Y) * W.PaceNow;
	}
	W.SpeedNow = W.VelNow.Size();
	W.LastAt = At;
	W.bLast = true;
	// facing where it goes (its walk, or the way out of the van's), turned there at most 600 deg/s (U62.20)
	float Want = W.EscT > 0.f ? FMath::RadiansToDegrees(FMath::Atan2(W.EscDir.Y, W.EscDir.X)) : FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X));
	float TurnRate = 600.f;
	if (!bOldWalk && W.EscT <= 0.f)
	{
		// (U67: where it really goes when it moves, a step aside too: facing its walk while it moved across it, it had
		// slid sideways; standing, it turns to its walk slowly)
		if (W.SpeedNow > 30.f)
		{
			Want = FMath::RadiansToDegrees(FMath::Atan2(W.VelNow.Y, W.VelNow.X));
			TurnRate = 300.f;
		}
		else
		{
			TurnRate = 90.f;
		}
	}
	W.Yaw = W.bYaw && bWasLast ? FMath::FixedTurn(W.Yaw, Want, TurnRate * StepDt) : Want;
	W.bYaw = true;
	W.Comp->SetWorldLocationAndRotation(At + FVector(0, 0, W.Lift), FRotator(0.f, W.Yaw + MeshYaw, 0.f));
}

void AElectroCrowd::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	FVector Cam;
	if (People.Num() == 0 || !CameraAt(GetWorld(), Cam))
	{
		return;
	}
	// over 400 m up nobody is seen: all hidden, nothing moved
	FVector Ground, D;
	const bool bHigh = Cam.Z > 40000.f;
	if (bHigh != bHidden)
	{
		for (FWalker& W : People)
		{
			W.Comp->SetVisibility(!bHigh && W.Comp->GetVisibleFlag(), true);
		}
		bHidden = bHigh;
	}
	CamAt = Cam;
	FVector CamFwd = FVector::ForwardVector;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager)
	{
		CamFwd = PC->PlayerCameraManager->GetCameraRotation().Vector();
	}
	if (bHigh)
	{
		Dress(0.f);
		return;
	}
	// -CrowdLineup: the first people, one of each body (and then again), in two rows 6-9 m before the camera, facing it
	// (for checking the people; nobody else walks)
	static const bool bLineup = FParse::Param(FCommandLine::Get(), TEXT("CrowdLineup"));
	if (bLineup)
	{
		const APlayerController* PC = GetWorld()->GetFirstPlayerController();
		const FRotator R = PC && PC->PlayerCameraManager ? PC->PlayerCameraManager->GetCameraRotation() : FRotator::ZeroRotator;
		const FVector F = FRotator(0.f, R.Yaw, 0.f).Vector(), Rt(-F.Y, F.X, 0.f);
		const int32 N = FMath::Min(People.Num(), 2 * Bodies.Num()), PerRow = (N + 1) / 2;
		for (int32 i = 0; i < People.Num(); ++i)
		{
			FWalker& W = People[i];
			if (i >= N)
			{
				W.Comp->SetVisibility(false, true);
				continue;
			}
			const int32 Row = i / PerRow, Col = i % PerRow;
			FVector P = Cam + F * (600.f + Row * 300.f) + Rt * ((Col - (PerRow - 1) * .5f) * 95.f + Row * 45.f);
			FHitResult Hit;
			if (GetWorld()->LineTraceSingleByChannel(Hit, P + FVector(0, 0, 300.f), P - FVector(0, 0, 3000.f), ECC_Visibility, GroundQ))
			{
				P = Hit.ImpactPoint;
			}
			W.Comp->SetWorldLocationAndRotation(P, FRotator(0.f, R.Yaw + 180.f + MeshYaw, 0.f));
			W.Comp->SetVisibility(true, true);
		}
		static int32 Told = 0;
		if (Told++ == 200)  // (once, a few seconds in: where the first people's hair is against their heads)
		{
			for (int32 i = 0; i < FMath::Min(N, 4); ++i)
			{
				const USkeletalMeshComponent* C = People[i].Comp;
				for (const USceneComponent* K : C->GetAttachChildren())
				{
					if (const UStaticMeshComponent* H = Cast<UStaticMeshComponent>(K))
					{
						UE_LOG(LogElectro, Display, TEXT("Lineup %d: hair %s at %s (head %s), extent %s, visible %d hidden %d, material %s"), i,
							*GetNameSafe(H->GetStaticMesh()), *H->Bounds.Origin.ToString(), *C->GetSocketLocation(TEXT("head")).ToString(),
							*H->Bounds.BoxExtent.ToString(), H->IsVisible(), H->bHiddenInGame, *GetNameSafe(H->GetMaterial(0)));
					}
				}
			}
		}
		if (!FParse::Param(FCommandLine::Get(), TEXT("CrowdFar")))  // (the near ones as their MetaHumans, as in the game)
		{
			Dress(DeltaSeconds);
		}
		return;
	}
	const float Dt = FMath::Min(DeltaSeconds, .1f);
	StepDt = Dt;
	static float TellAt = 40.f;  // (once, 40 s in: how many walk in sight, how far, at which level of detail)
	if (GetWorld()->GetTimeSeconds() > TellAt)
	{
		TellAt = 1e9f;
		int32 Shown = 0, Parts = 0, Lods[8] = {};
		double Far = 0.;
		for (const FWalker& W : People)
		{
			if (W.Comp->IsVisible() && W.Comp->WasRecentlyRendered(.5f))
			{
				++Shown;
				Far += FVector::Dist(W.Comp->GetComponentLocation(), Cam);
				++Lods[FMath::Clamp(W.Comp->GetPredictedLODLevel(), 0, 7)];
				Parts += W.Comp->GetAttachChildren().Num();
			}
		}
		UE_LOG(LogElectro, Display, TEXT("Crowd seen: %d of %d people, %.0f m away on average, %d parts on them, body LODs %d/%d/%d/%d/%d (of %d)"),
			Shown, People.Num(), Shown ? Far / Shown / 100. : 0., Parts, Lods[0], Lods[1], Lods[2], Lods[3], Lods[4],
			Bodies.Num() && Bodies[0] ? Bodies[0]->GetLODNum() : 0);
	}
	for (FClearStrip& St : Strips)
	{
		St.For -= Dt;
	}
	Strips.RemoveAll([](const FClearStrip& St) { return St.For <= 0.f; });
	// people do not walk through each other or the player: whoever comes near pushes them aside up to 1 m (to their
	// chosen side, kept while it lasts, so nobody flips from side to side; never into a wall, Place), eased in and out;
	// the one behind slows to the pace ahead, one crossing the way lets the other by, and nobody walks into the player
	// standing in the way
	TMap<FIntPoint, TArray<int32>> Cells;
	for (int32 i = 0; i < People.Num(); ++i)
	{
		if (People[i].Comp->GetVisibleFlag())
		{
			const FVector L = People[i].Comp->GetComponentLocation();
			Cells.FindOrAdd(FIntPoint(FMath::FloorToInt(L.X / 200.f), FMath::FloorToInt(L.Y / 200.f))).Add(i);
		}
	}
	TArray<TPair<FVector, FVector>> Vans;  // the fleet's vans in sight: their middle and their heading
	for (TActorIterator<AElectroFleet> It(GetWorld()); It; ++It)
	{
		for (int32 v = 0; v < It->Vehicles().Num(); ++v)
		{
			if (const UStaticMeshComponent* T = It->TruckOf(v); T && T->IsVisible() && !It->IsDriven(v) && FVector::DistSquared2D(T->GetComponentLocation(), Cam) < Radius * Radius)
			{
				Vans.Add({T->GetComponentLocation(), FRotator(0.f, T->GetComponentRotation().Yaw, 0.f).Vector()});
			}
		}
	}
	const APawn* Player = GetWorld()->GetFirstPlayerController() ? GetWorld()->GetFirstPlayerController()->GetPawn() : nullptr;
	const FVector Me = Player ? Player->GetActorLocation() - FVector(0, 0, 165.f) : FVector(1e9);  // the feet (the pawn is the eyes)
	// U67: every vehicle's body near the camera (the fleet's vans, the driven one too, and the traffic's cars): kept off
	NearBodies.Reset();
	static const bool bStatsOn = FParse::Param(FCommandLine::Get(), TEXT("CrowdStats"));
	if (!bOldWalk || bStatsOn)  // (-CrowdOld -CrowdStats: gathered, for the count only)
	{
		for (TActorIterator<AElectroFleet> It(GetWorld()); It; ++It)
		{
			for (int32 v = 0; v < It->Vehicles().Num(); ++v)
			{
				if (const UStaticMeshComponent* T = It->TruckOf(v); T && T->IsVisible() && FVector::DistSquared2D(T->GetComponentLocation(), Cam) < 7000.f * 7000.f)
				{
					FElectroBody Bd;
					Bd.Mid = T->GetComponentLocation();
					Bd.Fwd = FRotator(0.f, T->GetComponentRotation().Yaw, 0.f).Vector();
					Bd.HalfLen = 215.f;
					Bd.HalfW = 105.f;
					NearBodies.Add(Bd);
				}
			}
		}
		for (TActorIterator<AElectroTraffic> It(GetWorld()); It; ++It)
		{
			It->CarBodies(Cam, 7000.f, NearBodies);
		}
		for (TActorIterator<AElectroBoats> It(GetWorld()); It; ++It)  // U81: and the tram
		{
			It->TramBodies(Cam, 7000.f, NearBodies);
		}
	}
	static TWeakObjectPtr<AElectroFleet> FleetRef;
	if (!FleetRef.IsValid())
	{
		TActorIterator<AElectroFleet> It(GetWorld());
		FleetRef = It ? *It : nullptr;
	}
	static TWeakObjectPtr<AElectroTraffic> Traffic;  // a car in front (crossing a street): wait for it
	if (!Traffic.IsValid())
	{
		TActorIterator<AElectroTraffic> It(GetWorld());
		Traffic = It ? *It : nullptr;
	}
	TArray<float> Pace;
	Pace.SetNumUninitialized(People.Num());
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FWalker& W = People[i];
		Pace[i] = W.V;
		if (!W.Comp->GetVisibleFlag())
		{
			continue;
		}
		const FVector L = W.Comp->GetComponentLocation();
		const FVector Fwd = W.Comp->GetComponentRotation().RotateVector(FRotator(0.f, -MeshYaw, 0.f).RotateVector(FVector::ForwardVector));
		const FVector Right(-Fwd.Y, Fwd.X, 0.f);
		float Push = 0.f;
		auto Avoid = [&](const FVector& Gap, float Reach, float Weight)
		{
			const float Dist = FVector(Gap.X, Gap.Y, 0.f).Size();
			const float Ahead = FVector::DotProduct(Gap, Fwd);
			if (Dist >= Reach || Ahead < -30.f || FMath::Abs(Gap.Z) > 200.f)
			{
				return false;
			}
			const float Across = FVector::DotProduct(Gap, Right);
			if (FMath::Abs(Across) > 25.f && Push == 0.f && W.Aside == 0.f)
			{
				W.Dodge = Across > 0.f ? -1.f : 1.f;  // away from it, decided once
			}
			Push += W.Dodge * (Reach - Dist) * Weight;
			return Ahead > 0.f && FMath::Abs(Across) < 60.f;
		};
		if (Avoid(Me - L, 180.f, 1.4f) && FVector::Dist2D(Me, L) < 120.f)
		{
			Pace[i] = FMath::Min(Pace[i], 25.f);  // the player right in front: nearly stop while stepping round
		}
		if (Traffic.IsValid() && Traffic->Blocking(L, Fwd, 140.f, 60.f))
		{
			Pace[i] = 0.f;
		}
		if (!bOldWalk && W.ObDist < 160.f)  // (U67: an obstacle ahead: slower as it comes near, standing 45 cm short)
		{
			Pace[i] = FMath::Min(Pace[i], FMath::Max(W.ObDist - 45.f, 0.f) * 1.4f);
		}
		for (const TPair<FVector, FVector>& Van : Vans)  // a van near: out of its way, waiting if it is right in front
		{
			const FVector C = Van.Key + Van.Value * FMath::Clamp(FVector::DotProduct(L - Van.Key, Van.Value), -320.f, 320.f);
			if (FVector::Dist2D(C, L) < 450.f && Avoid(C - L, 320.f, 2.f) && FVector::Dist2D(C, L) < 220.f)
			{
				Pace[i] = FMath::Min(Pace[i], 15.f);
			}
		}
		const FIntPoint C(FMath::FloorToInt(L.X / 200.f), FMath::FloorToInt(L.Y / 200.f));
		for (int32 dx = -1; dx <= 1; ++dx)
		{
			for (int32 dy = -1; dy <= 1; ++dy)
			{
				if (const TArray<int32>* Cell = Cells.Find(C + FIntPoint(dx, dy)))
				{
					for (int32 j : *Cell)
					{
						if (j != i && Avoid(People[j].Comp->GetComponentLocation() - L, 90.f, 1.f))
						{
							// the one ahead on the same walk: its pace; anyone else across the way: let them by
							Pace[i] = FMath::Min(Pace[i], People[j].Dir == W.Dir && People[j].Walk == W.Walk ? People[j].V * .9f : W.V * .3f);
						}
					}
				}
			}
		}
		// the driven van (Clear): whoever is in its strip (its body and where it is in 2.5 s, 2.1 m each side of its line)
		// gets out of it, running, facing the way it runs: away from the van's line on the side it is on (the other, with
		// a wall there and room on the other); never across the line (they had run through the van). Out, it waits while
		// the van is near, facing its walk again; its walk leading back into the van's way, it turns back (U62.20, U62.21:
		// before, it stood and slid sideways, "kayarak", and with no room on a narrow pavement did not move at all)
		W.Flee = FMath::Max(W.Flee - Dt, 0.f);
		W.FlipIn = FMath::Max(W.FlipIn - Dt, 0.f);
		FVector WP, WD;
		Walks[W.Walk].At(W.S, WP, WD);
		const FVector2D WF = FVector2D(WD.X, WD.Y).GetSafeNormal() * W.Dir, WR(-WF.Y, WF.X);  // the walk's way and its right
		bool bNear = false;
		for (const FClearStrip& St : Strips)
		{
			const FVector ClearFrom = St.From, ClearDir = St.Dir;
			const float ClearLen = St.Len, ClearHalf = St.Half;
			const FVector G = L - ClearFrom;
			const FVector2D Perp(-ClearDir.Y, ClearDir.X);
			const float Along = FVector::DotProduct(G, ClearDir), Across = G.X * Perp.X + G.Y * Perp.Y;
			const bool bInStrip = Along > 0.f && Along < ClearLen && FMath::Abs(Across) < ClearHalf + 60.f && FMath::Abs(G.Z) < 250.f;
			bNear |= Along > -300.f && Along < ClearLen + 200.f && FMath::Abs(Across) < ClearHalf + 250.f && FMath::Abs(G.Z) < 250.f;
			if (bInStrip && W.EscT <= 0.f)
			{
				// the room each way across the walk (Place's traces: to a wall or the kerb), what each side needs
				float S = FMath::Abs(Across) < 30.f ? (W.RoomR >= W.RoomL ? 1.f : -1.f) * (FVector2D::DotProduct(Perp, WR) >= 0.f ? 1.f : -1.f)
				                                   : (Across >= 0.f ? 1.f : -1.f);
				auto Room = [&](float Sg)
				{
					const float Lat = FVector2D::DotProduct(Perp * Sg, WR);  // how much of the way out is across the walk
					const float Off = W.Side + W.Aside;
					const float Have = Lat >= 0.f ? W.RoomR - Off : W.RoomL + Off;
					const float Need = (ClearHalf + 110.f - Sg * Across) * FMath::Abs(Lat);
					return Have - Need;
				};
				if (Room(S) < 0.f && Room(-S) > Room(S) && FMath::Abs(Across) < ClearHalf)
				{
					S = -S;
				}
				const float Need = ClearHalf + 110.f - S * Across;
				W.EscDir = FVector2f(Perp * S);
				W.Rush = Along < 450.f + ClearLen * .3f ? 420.f : 260.f;  // (in front of it or beside it: a run; further: a brisk walk)
				W.EscT = FMath::Clamp(Need / W.Rush, .3f, 3.f);
				W.Comp->SetPlayRate(W.Rush / AnimSpeed);
			}
		}
		if (W.EscT > 0.f)
		{
			W.EscT -= Dt;
			const FVector2D E(W.EscDir);
			Pace[i] = FVector2D::DotProduct(E, WF) * W.Rush;  // (along the walk: its pace, back or on)
			const float Lat = FVector2D::DotProduct(E, WR) * W.Rush * Dt;  // (across it: its place)
			W.Side += Lat;
			W.Flee = 1.5f;
			if (W.EscT <= 0.f)
			{
				W.Rush = 0.f;
				W.Aside = 0.f;
				if (FVector2D::DotProduct(WF, -E) > .3f)  // (its walk leads back into the van's way: the other way)
				{
					TurnBack(W);
				}
				W.Frac = W.Side >= 0.f ? W.Side / FMath::Max(W.RoomR, 1.f) : W.Side / FMath::Max(W.RoomL, 1.f);  // (it keeps where it went)
			}
			continue;
		}
		if (W.Flee > 0.f)
		{
			Pace[i] = 0.f;  // (out of the way: it waits while the van is near)
			if (bNear)
			{
				W.Flee = FMath::Max(W.Flee, .5f);
			}
			continue;
		}
		const float Out = W.Side + FMath::Clamp(Push * 1.5f, -170.f, 170.f);  // a wall on the side it steps to: the other way, if there is room
		if (W.FlipIn <= 0.f && ((Push > 0.f && Out > W.RoomR && W.RoomL > 60.f) || (Push < 0.f && -Out > W.RoomL && W.RoomR > 60.f)))
		{
			W.Dodge = -W.Dodge;
			W.FlipIn = 1.5f;
		}
		W.Aside = FMath::FInterpTo(W.Aside, FMath::Clamp(Push * 1.5f, -170.f, 170.f), Dt, 2.5f);  // (walls hold it: Place)
		if (FMath::Abs(W.Aside) < 1.f && Push == 0.f)
		{
			W.Aside = 0.f;
		}
	}
	static float EscLogAt = 0.f;  // (for checking: how many are getting out of the van's way, how many wait, every 5 s)
	EscLogAt += Dt;
	if (EscLogAt > 5.f && Strips.Num())
	{
		EscLogAt = 0.f;
		int32 Esc = 0, Wait = 0;
		for (const FWalker& W : People)
		{
			Esc += W.EscT > 0.f;
			Wait += W.EscT <= 0.f && W.Flee > 0.f;
		}
		UE_LOG(LogTemp, Display, TEXT("Crowd by the van: %d getting out of its way, %d waiting"), Esc, Wait);
	}
	for (int32 i = 0; i < People.Num(); ++i)
	{
		FWalker& W = People[i];
		const FElectroPath& Path = Walks[W.Walk];
		// the fleet's route ahead (a walk crossing its street): back the way they came; again within 2 s (a scrap of walk
		// between two of its streets): it stands (turning each frame there, it had jumped from one side of its walk to
		// the other)
		W.TurnIn = FMath::Max(W.TurnIn - Dt, 0.f);
		// (the roadway likewise: nobody walks on it, nobody crosses it)
		if (Pace[i] > 0.f && W.Flee <= 0.f)
		{
			FVector Now, Ahead;
			Path.At(W.S, Now, D);
			Path.At(W.S + W.Dir * 150.f, Ahead, D);
			auto Barred = [&](const FVector& Q) { return (FleetRef.IsValid() && FleetRef->RouteCells().Contains(AElectroFleet::RouteCell(Q))) || OnRoad(Q); };
			if (Barred(Ahead) && !Barred(Now))
			{
				// (U62.9: the other way barred too within 25 m, a scrap of walk between two of the route's streets or
				// the roadway: it had turned at each end, to and fro. It stands instead, and starts elsewhere unseen)
				bool bBoth = W.TurnIn > 0.f;
				for (float Back = 150.f; Back <= 2500.f && !bBoth; Back += 150.f)
				{
					FVector Q;
					Path.At(W.S - W.Dir * Back, Q, D);
					bBoth = Barred(Q);
				}
				if (bBoth)
				{
					W.bStuck = true;
				}
				else
				{
					TurnBack(W);
					W.TurnIn = bOldWalk ? 2.f : 10.f;  // (U67: and again within 10 s it stands: "kısa mesafeler arasında git gel")
				}
			}
		}
		if (W.bStuck)
		{
			Pace[i] = 0.f;
		}
		if (bOldWalk || W.EscT > 0.f)
		{
			W.S += W.Dir * Pace[i] * Dt;
			W.PaceNow = FMath::FInterpTo(W.PaceNow, Pace[i], Dt, 6.f);
		}
		else
		{
			// (U67: its pace changes as a walker's does, up 2.5 m/s², down 4.5 m/s², and it moves at that pace: at once to
			// the new pace while its feet eased to it, it had slid)
			W.PaceNow += FMath::Clamp(Pace[i] - W.PaceNow, -450.f * Dt, 250.f * Dt);
			W.S += W.Dir * W.PaceNow * Dt;
		}
		const float Moving = bOldWalk ? (W.EscT > 0.f ? W.Rush : FMath::Abs(W.PaceNow)) : W.SpeedNow;
		if (W.Comp->GetVisibleFlag() && FMath::Abs(Moving / AnimSpeed - W.Comp->GetPlayRate()) > .03f)  // (the feet at its pace: standing still, not walking on the spot)
		{
			W.Comp->SetPlayRate(Moving / AnimSpeed);
		}
		Path.At(W.S, Ground, D);
		// someone on the route all the same (walking a square across it, just started beside someone): out of sight,
		// they start again elsewhere
		const bool bOnRoute = FleetRef.IsValid() && FleetRef->RouteCells().Contains(AElectroFleet::RouteCell(Ground));
		const bool bUnseen = FVector::Dist2D(Ground, Cam) > 4000.f || FVector::DotProduct(Ground - Cam, CamFwd) < 0.f;
		if (!W.Comp->GetVisibleFlag() || W.S < 0.f || W.S > Path.Length() || FVector::Dist2D(Ground, Cam) > Radius * 1.25f
			|| ((bOnRoute || OnRoad(Ground)) && FVector::Dist2D(Ground, Cam) > 1500.f) || (W.bStuck && bUnseen))
		{
			W.bStuck = false;
			W.PaceNow = W.V;
			if (!Respawn(W, Cam))
			{
				W.Comp->SetVisibility(false, true);
				continue;
			}
			W.Comp->SetVisibility(true, true);
			W.bSnap = true;
			W.Flee = W.Rush = W.EscT = 0.f;
			W.bYaw = false;
			W.bLast = false;
			W.ObAside = W.ObWant = W.ObT = 0.f;
			W.ObDist = 1e9f;
			W.SpeedNow = W.V;
			W.Comp->SetPlayRate(W.V / AnimSpeed);
		}
		Place(W);
	}
	// U67: nobody inside another: pairs closer than 55 cm pushed apart, each half the way, along its walk and across it
	// (its place across kept there, so they do not drift back into each other)
	if (!bOldWalk)
	{
		TMap<FIntPoint, TArray<int32>> Cl;
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FWalker& W = People[i];
			if (W.Comp->GetVisibleFlag() && FVector::DistSquared2D(W.LastAt, Cam) < 6000.f * 6000.f)
			{
				Cl.FindOrAdd(FIntPoint(FMath::FloorToInt(W.LastAt.X / 100.f), FMath::FloorToInt(W.LastAt.Y / 100.f))).Add(i);
			}
		}
		for (const TPair<FIntPoint, TArray<int32>>& Cell : Cl)
		{
			for (int32 i : Cell.Value)
			{
				for (int32 dx = 0; dx <= 1; ++dx)
				{
					for (int32 dy = -1; dy <= 1; ++dy)
					{
						if (dx == 0 && dy < 0)
						{
							continue;
						}
						const TArray<int32>* Other = Cl.Find(Cell.Key + FIntPoint(dx, dy));
						if (!Other)
						{
							continue;
						}
						for (int32 j : *Other)
						{
							if ((dx == 0 && dy == 0 && j <= i))
							{
								continue;
							}
							FWalker& A = People[i];
							FWalker& B = People[j];
							FVector G = B.LastAt - A.LastAt;
							G.Z = 0.f;
							const float Gd = G.Size();
							if (Gd >= 55.f || FMath::Abs(B.LastAt.Z - A.LastAt.Z) > 150.f)
							{
								continue;
							}
							const FVector N = Gd > 1.f ? G / Gd : FVector(1.f, 0.f, 0.f);
							const float Half = (55.f - Gd) * .5f;
							for (const auto& [Wk, Sg] : {TPair<FWalker*, float>(&A, -1.f), TPair<FWalker*, float>(&B, 1.f)})
							{
								FVector WP, WD;
								Walks[Wk->Walk].At(Wk->S, WP, WD);
								const FVector Dd = WD * Wk->Dir, Rt = FVector(-Dd.Y, Dd.X, 0.f).GetSafeNormal();
								const FVector Push = N * (Sg * Half);
								Wk->S += FVector::DotProduct(Push, Dd) * Wk->Dir;
								const float dOff = FVector::DotProduct(Push, Rt);
								Wk->OffNow += dOff;
								Wk->Aside += dOff;
								Wk->LastAt += Push;
								Wk->Comp->SetWorldLocation(Wk->Comp->GetComponentLocation() + Push);
							}
						}
					}
				}
			}
		}
	}
	static const bool bStats = FParse::Param(FCommandLine::Get(), TEXT("CrowdStats"));
	if (bStats)
	{
		Stats(Dt);
	}
	Dress(Dt);
}

void AElectroCrowd::Dress(float Dt)
{
	if (Near.Num() == 0)
	{
		return;
	}
	const bool bHigh = CamAt.Z > 40000.f;
	DressIn -= Dt;
	if (bHigh || DressIn <= 0.f)  // who is nearest now: the MetaHumans kept on those still among them, the rest moved
	{
		DressIn = .4f;
		TArray<TPair<float, int32>> Close;
		if (!bHigh)
		{
			for (int32 i = 0; i < People.Num(); ++i)
			{
				if (People[i].Comp->GetVisibleFlag())
				{
					const float D = FVector::Dist(People[i].Comp->GetComponentLocation(), CamAt);
					if (D < NearRadius)
					{
						Close.Emplace(D, i);
					}
				}
			}
			Close.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
			Close.SetNum(FMath::Min(Close.Num(), Near.Num()));
		}
		TSet<int32> Want;
		for (const TPair<float, int32>& C : Close)
		{
			Want.Add(C.Value);
		}
		for (FNear& Nr : Near)  // off those who left the nearest
		{
			if (Nr.Who >= 0 && !Want.Contains(Nr.Who))
			{
				People[Nr.Who].Comp->SetHiddenInGame(false, true);
				Nr.Who = -1;
				Nr.Actor->SetActorHiddenInGame(true);
			}
			if (Nr.Who >= 0)
			{
				Want.Remove(Nr.Who);
			}
		}
		for (int32 Pass = 0; Pass < 2; ++Pass)  // onto the newly near: each its own MetaHuman first (the same body), then any free
		for (FNear& Nr : Near)
		{
			if (Nr.Who < 0 && Want.Num() > 0)
			{
				int32 i = INDEX_NONE;
				for (int32 w : Want)
				{
					if (Pass == 1 || !PartOf.Num() || People[w].Body == Nr.Class)
					{
						i = w;
						break;
					}
				}
				if (i == INDEX_NONE)
				{
					continue;
				}
				Want.Remove(i);
				Nr.Who = i;
				if (PartOf.Num())  // its clothes in the walker's colours
				{
					int32 g = 0;
					for (UMaterialInstanceDynamic* D : Nr.Cloth)
					{
						if (!D)
						{
							++g;
							continue;
						}
						if (People[i].Colours.IsValidIndex(2 * g + 1))
						{
							D->SetVectorParameterValue(TEXT("diffuse_color_1"), People[i].Colours[2 * g]);
							D->SetVectorParameterValue(TEXT("diffuse_color_2"), People[i].Colours[2 * g + 1]);
						}
					}
				}
				People[i].Comp->SetHiddenInGame(true, true);  // (hidden in game only: its visible flag still says it walks)
				Nr.Actor->SetActorHiddenInGame(false);
			}
		}
	}
	for (FNear& Nr : Near)  // where the walker is, the way it goes, at its pace
	{
		if (Nr.Who < 0)
		{
			continue;
		}
		const FWalker& W = People[Nr.Who];
		Nr.Actor->SetActorLocationAndRotation(W.Comp->GetComponentLocation(), W.Comp->GetComponentRotation());
		if (Nr.Body)  // (U62.9: at its pace; standing, MetaHuman Creator's stand)
		{
			const float P = bOldWalk ? (W.EscT > 0.f ? W.Rush : FMath::Abs(W.PaceNow)) : W.SpeedNow;  // (U67: how fast it really moves)
			const int32 Want = P < 15.f ? 0 : (P > 300.f && MetaHumanRun ? 2 : 1);  // (stand, walk, run: U62.20)
			if (Want != Nr.Anim && (Want != 0 || P < 15.f) && (Nr.Anim != 0 || P > 30.f))
			{
				UAnimationAsset* A = Want == 0 ? MetaHumanIdle.Get() : Want == 2 ? MetaHumanRun.Get() : MetaHumanWalk.Get();
				if (A)
				{
					Nr.Body->PlayAnimation(A, true);
					Nr.Body->SetPosition(Want == 0 ? 0.f : Rng.FRand());
					Nr.Anim = Want;
				}
			}
			Nr.Body->SetPlayRate(Nr.Anim == 0 ? 1.f : Nr.Anim == 2 ? P / 380.f : P / MetaHumanAnimSpeed);  // (the run loop's pace about 3.8 m/s)
		}
	}
}

// ---------------------------------------------------------------- boats

AElectroBoats::AElectroBoats()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AElectroBoats::BeginPlay()
{
	Super::BeginPlay();
	Bell = LoadObject<USoundBase>(nullptr, TEXT("/Game/Sound/tram_bell.tram_bell"));
	BellFade = NewObject<USoundAttenuation>(this);
	BellFade->Attenuation.bAttenuate = true;
	BellFade->Attenuation.bSpatialize = true;
	BellFade->Attenuation.AttenuationShape = EAttenuationShape::Sphere;
	BellFade->Attenuation.AttenuationShapeExtents = FVector(400.f, 0.f, 0.f);  // full within 4 m, gone at 64 m
	BellFade->Attenuation.FalloffDistance = 6000.f;
	UE_LOG(LogElectro, Display, TEXT("Tram bell: %s"), Bell ? TEXT("found") : TEXT("missing"));
	Cum.SetNum(Routes.Num());
	for (int32 r = 0; r < Routes.Num(); ++r)
	{
		const FElectroBoatRoute& R = Routes[r];
		Cum[r].Add(0.f);
		for (int32 i = 1; i < R.Points.Num(); ++i)
		{
			Cum[r].Add(Cum[r].Last() + FVector::Dist2D(R.Points[i], R.Points[i - 1]));
		}
		for (int32 n = 0; n < R.Count; ++n)
		{
			FBoat B;
			B.Route = r;
			B.Phase = float(n) / FMath::Max(R.Count, 1);
			B.Comp = NewObject<UStaticMeshComponent>(this);
			B.Comp->SetStaticMesh(R.Mesh);
			B.Comp->SetupAttachment(RootComponent);
			B.Comp->SetMobility(EComponentMobility::Movable);
			B.Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			B.Comp->bAffectDistanceFieldLighting = false;
			B.Comp->RegisterComponent();
			Boats.Add(B);
		}
	}
}

void AElectroBoats::MeasureRails()
{
	// each sample [x, y, z guess] (cm): down from 3 m over the guess to 3 m under, the highest of the city's squares'
	// surfaces there (actors "sq_*": not a lamp, a sign, a car or a person); none: -1e9
	const FString In = FPaths::ProjectDir() / TEXT("Import/istiklal/rail_samples.json"), Out = FPaths::ProjectDir() / TEXT("Import/istiklal/rail_ground.json");
	FString Text;
	TArray<TSharedPtr<FJsonValue>> Arr;
	if (!FFileHelper::LoadFileToString(Text, *In) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Arr))
	{
		UE_LOG(LogElectro, Warning, TEXT("RailGround: no %s"), *In);
		return;
	}
	FString Res = TEXT("[");
	int32 Hit = 0;
	for (int32 k = 0; k < Arr.Num(); ++k)
	{
		const TArray<TSharedPtr<FJsonValue>>& P = Arr[k]->AsArray();
		const FVector G(P[0]->AsNumber(), P[1]->AsNumber(), P[2]->AsNumber());
		TArray<FHitResult> Hits;
		FCollisionQueryParams Q(TEXT("ElectroRailGround"), true);
		GetWorld()->LineTraceMultiByObjectType(Hits, G + FVector(0, 0, 300.f), G - FVector(0, 0, 300.f), FCollisionObjectQueryParams(ECC_WorldStatic), Q);
		double Z = -1e9;
		for (const FHitResult& H : Hits)
		{
#if WITH_EDITOR
			const bool bSquare = H.GetActor() && H.GetActor()->GetActorLabel().StartsWith(TEXT("sq_"));
#else
			const bool bSquare = H.GetActor() != nullptr;
#endif
			if (bSquare)
			{
				Z = FMath::Max(Z, H.ImpactPoint.Z);
			}
		}
		Hit += Z > -1e8;
		Res += FString::Printf(TEXT("%s[%.0f,%.0f,%.1f]"), k ? TEXT(",") : TEXT(""), G.X, G.Y, Z);
	}
	Res += TEXT("]");
	FFileHelper::SaveStringToFile(Res, *Out);
	UE_LOG(LogElectro, Display, TEXT("RailGround: %d of %d samples on a square's surface -> %s"), Hit, Arr.Num(), *Out);
}

void AElectroBoats::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Time += DeltaSeconds;
	static bool bMeasure = FParse::Param(FCommandLine::Get(), TEXT("RailGround"));
	if (bMeasure && Time > 12.f)
	{
		bMeasure = false;
		MeasureRails();
		FPlatformMisc::RequestExit(false);
	}
	for (FBoat& B : Boats)
	{
		const FElectroBoatRoute& R = Routes[B.Route];
		const TArray<float>& C = Cum[B.Route];
		if (R.Points.Num() == 0)
		{
			continue;
		}
		const float L = C.Last();
		float S = 0.f, Sign = 1.f;
		bool bMoored = R.Speed <= 0.f || L <= 0.f;
		if (!bMoored)
		{
			const float Run = L / R.Speed;
			const float Cycle = R.bShuttle ? 2.f * (Run + R.Dwell) : Run;
			float T = FMath::Fmod(Time + B.Phase * Cycle, Cycle);
			if (!R.bShuttle)
			{
				S = T * R.Speed;
			}
			else if (T < R.Dwell)
			{
				S = 0.f;
				bMoored = true;
			}
			else if (T < R.Dwell + Run)
			{
				S = (T - R.Dwell) * R.Speed;
			}
			else if (T < 2.f * R.Dwell + Run)
			{
				S = L;
				Sign = -1.f;
				bMoored = true;
			}
			else
			{
				S = L - (T - 2.f * R.Dwell - Run) * R.Speed;
				Sign = -1.f;
			}
		}
		int32 i = 1;
		while (i < C.Num() - 1 && C[i] < S)
		{
			++i;
		}
		FVector Pos = R.Points[0], Dir = FVector::ForwardVector;
		if (C.Num() > 1)
		{
			const float A = FMath::Clamp((S - C[i - 1]) / FMath::Max(C[i] - C[i - 1], 1.f), 0.f, 1.f);
			Pos = FMath::Lerp(R.Points[i - 1], R.Points[i], A);
			Dir = (R.Points[i] - R.Points[i - 1]).GetSafeNormal2D() * Sign;
		}
		const float W = Time + B.Phase * 37.f + B.Route * 11.f;  // the waves: heave, roll and pitch
		const float Rock = R.bRock ? 1.f : 0.f;
		if (!R.bFollowZ)
		{
			Pos.Z = R.Points[0].Z;
		}
		Pos.Z += FMath::Sin(W * .7f) * 18.f * Rock;
		if (!R.bRock && !bMoored)  // U81.10: people get out of the tram's way: its body and the next 4 s ahead, 0.6 m each side
		{
			if (!CrowdRef.IsValid())
			{
				TActorIterator<AElectroCrowd> It(GetWorld());
				CrowdRef = It ? *It : nullptr;
			}
			if (AElectroCrowd* Cr = CrowdRef.Get())
			{
				const FBox Bx = R.Mesh ? R.Mesh->GetBoundingBox() : FBox(FVector(-400.f), FVector(400.f));
				Cr->Clear(Pos - Dir * Bx.GetExtent().X, Dir, 2.f * Bx.GetExtent().X + R.Speed * 4.f, Bx.GetExtent().Y + 60.f, 100 + int32(&B - Boats.GetData()));
			}
		}
		if (!R.bRock && Bell)  // the tram's bell: leaving a stop, and every 15-45 s on the way
		{
			B.BellIn -= DeltaSeconds;
			if ((B.bWasMoored && !bMoored) || (!bMoored && B.BellIn <= 0.f))
			{
				UGameplayStatics::PlaySoundAtLocation(this, Bell, Pos + FVector(0, 0, 250.f), FRotator::ZeroRotator, 1.f, 1.f, 0.f, BellFade);
				B.BellIn = BellRng.FRandRange(15.f, 45.f);
				UE_LOG(LogElectro, Display, TEXT("Tram bell rung at %.0f s (%s)"), Time, B.bWasMoored ? TEXT("leaving a stop") : TEXT("on the way"));
			}
		}
		B.Comp->SetWorldLocationAndRotation(Pos, FRotator(FMath::Sin(W * .45f) * .8f * Rock, FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X)), FMath::Sin(W * .55f) * 1.6f * Rock));
		B.bWasMoored = bMoored;
	}
}

void AElectroBoats::TramBodies(const FVector& P, float R, TArray<FElectroBody>& Out) const
{
	for (const FBoat& B : Boats)
	{
		const FElectroBoatRoute& Rt = Routes[B.Route];
		if (Rt.bRock || !Rt.Mesh || !B.Comp || FVector::DistSquared2D(B.Comp->GetComponentLocation(), P) > R * R)
		{
			continue;
		}
		const FBox Bx = Rt.Mesh->GetBoundingBox();
		FElectroBody Bd;
		Bd.Mid = B.Comp->GetComponentTransform().TransformPosition(Bx.GetCenter() * FVector(1, 1, 0));
		Bd.Fwd = FRotator(0.f, B.Comp->GetComponentRotation().Yaw, 0.f).Vector();
		Bd.HalfLen = Bx.GetExtent().X;
		Bd.HalfW = Bx.GetExtent().Y;
		Out.Add(Bd);
	}
}

int32 AElectroBoats::TramNear(const FVector& At, float Reach) const
{
	int32 Best = -1;
	float BestD = Reach;
	for (int32 i = 0; i < Boats.Num(); ++i)
	{
		const FElectroBoatRoute& R = Routes[Boats[i].Route];
		if (R.bRock || !R.Mesh || !Boats[i].Comp)  // (boats rock; the tram does not)
		{
			continue;
		}
		const FVector L = Boats[i].Comp->GetComponentTransform().InverseTransformPosition(At);
		const float D = FMath::Sqrt(R.Mesh->GetBoundingBox().ComputeSquaredDistanceToPoint(L));
		if (D < BestD)
		{
			BestD = D;
			Best = i;
		}
	}
	return Best;
}

// ---------------------------------------------------------------- the time of day

AElectroDayNight::AElectroDayNight()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AElectroDayNight::BeginPlay()
{
	Super::BeginPlay();
	FParse::Value(FCommandLine::Get(), TEXT("-Hour="), Hour);  // -Hour=21.5 for a shot at night
	if (Props && LampMesh)
	{
		for (const FElectroInstanceSet& S : Props->Sets)
		{
			if (S.Mesh == LampMesh)
			{
				for (const FTransform& T : S.Transforms)
				{
					LampHeads.Add(T.TransformPosition(FVector(162.f, 0.f, 700.f)));  // under the lamp's head (lamp_mesh)
				}
			}
		}
	}
	// the moon: a faint blue light high in the south-west that also lights the sky (the atmosphere's second light)
	Moon = NewObject<UDirectionalLightComponent>(this);
	Moon->SetupAttachment(RootComponent);
	Moon->SetMobility(EComponentMobility::Movable);
	Moon->SetLightColor(FLinearColor(.62f, .72f, 1.f));
	Moon->SetAtmosphereSunLight(true);
	Moon->SetAtmosphereSunLightIndex(1);
	Moon->SetCastShadows(false);
	Moon->SetWorldRotation(FRotator(-48.f, 40.f, 0.f));
	Moon->RegisterComponent();
	for (int32 i = 0; i < LampLights; ++i)
	{
		UPointLightComponent* L = NewObject<UPointLightComponent>(this);
		L->SetupAttachment(RootComponent);
		L->SetMobility(EComponentMobility::Movable);
		L->SetIntensityUnits(ELightUnits::Lumens);
		L->SetIntensity(3500.f);  // a 30 W LED street lamp
		L->SetLightColor(FLinearColor(1.f, .78f, .52f));
		L->SetAttenuationRadius(2600.f);
		L->SetCastShadows(false);
		L->SetVisibility(false);
		L->RegisterComponent();
		Lights.Add(L);
	}
	Apply();
}

void AElectroDayNight::Apply()
{
	// the sun at Istanbul (41.03° N) on 31 October: declination -14.3°, solar noon 12:48 (UTC+3)
	const float Lat = FMath::DegreesToRadians(41.03f), Dec = FMath::DegreesToRadians(-14.3f);
	const float H = FMath::DegreesToRadians(15.f * (Hour - 12.8f));
	const float SinE = FMath::Sin(Lat) * FMath::Sin(Dec) + FMath::Cos(Lat) * FMath::Cos(Dec) * FMath::Cos(H);
	const float E = FMath::RadiansToDegrees(FMath::Asin(SinE));
	const float Az = FMath::Atan2(FMath::Sin(H), FMath::Cos(H) * FMath::Sin(Lat) - FMath::Tan(Dec) * FMath::Cos(Lat)) + PI;  // from north, clockwise
	Night = 1.f - FMath::SmoothStep(-7.f, 4.f, E);  // 0 with the sun 4° up, 1 at 7° below the horizon
	if (Sun)
	{
		// the light travels away from the sun: east is +x, north is -y
		const float Yaw = FMath::RadiansToDegrees(FMath::Atan2(FMath::Cos(Az), -FMath::Sin(Az)));
		Sun->SetActorRotation(FRotator(-FMath::Max(E, -4.f), Yaw, 0.f));
		Sun->GetLightComponent()->SetIntensity(75000.f * FMath::Clamp((E + 2.f) / 8.f, 0.f, 1.f));
		float Disk = 1.f;  // -SunDisk=<scale>: the sun's disc in the sky (and in the sky light's capture of it)
		if (FParse::Value(FCommandLine::Get(), TEXT("-SunDisk="), Disk))
		{
			if (UDirectionalLightComponent* DL = Cast<UDirectionalLightComponent>(Sun->GetLightComponent()))
			{
				DL->SetAtmosphereSunDiskColorScale(FLinearColor(Disk, Disk, Disk));
			}
		}
	}
	if (Moon)
	{
		Moon->SetIntensity(.4f * Night);  // lux: a bright moonlit night
		Moon->SetVisibility(Night > .01f);
	}
	if (Post)  // EV100 from 14.5-15.5 by day to 4.5-6 at night (the eye adapts within; U62: 1-3, a moonlit field's, washed
	{          // the lit city and the cab out white: the frame's mean 123/255; at 3.5-5 still 80)
		Post->Settings.AutoExposureMinBrightness = FMath::Lerp(14.5f, 4.5f, Night);
		Post->Settings.AutoExposureMaxBrightness = FMath::Lerp(15.5f, 6.f, Night);
	}
	if (Params)
	{
		UKismetMaterialLibrary::SetScalarParameterValue(this, Params, TEXT("Night"), Night);
		// U75: the cab's pictures in the day's light: as they are under a high sun, warmer and a fifth dimmer under a low
		// one (the sun under 22°: the picture's own light is a noon's), as they are again at night (their own lamps)
		const float Low = (1.f - FMath::SmoothStep(4.f, 22.f, E)) * (1.f - Night);
		UKismetMaterialLibrary::SetVectorParameterValue(this, Params, TEXT("CabTint"),
			FMath::Lerp(FLinearColor(1.f, 1.f, 1.f), FLinearColor(.86f, .66f, .47f), Low));
	}
	for (UPointLightComponent* L : Lights)
	{
		L->SetVisibility(Night > .3f && L->GetComponentLocation() != FVector::ZeroVector);
	}
	LampTimer = 0.f;
}

void AElectroDayNight::CabAt(const FVector& Eye, float Dt)
{
	// U75: is the driven cab in the sun? A ray from over its roof towards the sun, five times a second; in shade (a
	// building's, a tree's, an underpass) the cab's pictures at 0.58 of their light, eased over about a third of a second
	if (!Params || !Sun)
	{
		return;
	}
	const float Now = GetWorld()->GetTimeSeconds();
	if (Now >= CabTraceAt)
	{
		CabTraceAt = Now + .2f;
		const FVector ToSun = -Sun->GetActorForwardVector();
		FHitResult Hit;
		FCollisionQueryParams Q(TEXT("ElectroCabShade"), true);
		const FVector From = Eye + FVector(0.f, 0.f, 120.f) + ToSun * 150.f;  // (clear of the van's own roof)
		const bool bShade = ToSun.Z > .03f && GetWorld()->LineTraceSingleByChannel(Hit, From, From + ToSun * 40000.f, ECC_Visibility, Q);
		const float To = FMath::Lerp(bShade ? .58f : 1.f, 1.f, Night);
		if (FMath::Abs(To - CabShadeTo) > .01f)
		{
			UE_LOG(LogTemp, Verbose, TEXT("Cab light: %s (%.2f)"), bShade ? TEXT("shade") : TEXT("sun"), To);
		}
		CabShadeTo = To;
	}
	CabShade = FMath::FInterpTo(CabShade, CabShadeTo, Dt, 3.f);
	UKismetMaterialLibrary::SetScalarParameterValue(this, Params, TEXT("CabShade"), CabShade);
}

void AElectroDayNight::PlaceLamps()
{
	FVector Cam;
	if (!CameraAt(GetWorld(), Cam) || LampHeads.Num() == 0)
	{
		return;
	}
	TArray<TPair<float, int32>> Near;
	Near.Reserve(1024);
	for (int32 i = 0; i < LampHeads.Num(); ++i)
	{
		const float D = FVector::DistSquared(LampHeads[i], Cam);
		if (D < 60000.f * 60000.f)
		{
			Near.Add({D, i});
		}
	}
	Near.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	for (int32 i = 0; i < Lights.Num(); ++i)
	{
		const bool bOn = i < Near.Num() && Night > .3f;
		if (bOn)
		{
			Lights[i]->SetWorldLocation(LampHeads[Near[i].Value]);
		}
		Lights[i]->SetVisibility(bOn);
	}
}

void AElectroDayNight::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (DayMinutes > 0.f)
	{
		Hour = FMath::Fmod(Hour + DeltaSeconds * 24.f / (DayMinutes * 60.f), 24.f);
		Apply();
	}
	LampTimer -= DeltaSeconds;
	if (LampTimer <= 0.f && Night > .3f)
	{
		PlaceLamps();
		LampTimer = .5f;
	}
}

bool AElectroCrowd::Blocking(const FVector& From, const FVector& Dir, float Len, float HalfWidth) const
{
	for (const FWalker& W : People)
	{
		if (!W.Comp->GetVisibleFlag())
		{
			continue;
		}
		const FVector G = W.Comp->GetComponentLocation() - From;
		const float Ahead = FVector::DotProduct(G, Dir);
		if (Ahead > -60.f && Ahead < Len && FMath::Abs(FVector::CrossProduct(Dir, G).Z) < HalfWidth && FMath::Abs(G.Z) < 250.f)
		{
			return true;
		}
	}
	return false;
}

void AElectroCrowd::Clear(const FVector& From, const FVector& Dir, float Len, float HalfWidth, int32 Id)
{
	FClearStrip* St = Strips.FindByPredicate([Id](const FClearStrip& S) { return S.Id == Id; });
	if (!St)
	{
		St = &Strips.AddDefaulted_GetRef();
		St->Id = Id;
	}
	St->From = From;
	St->Dir = FVector(Dir.X, Dir.Y, 0.f).GetSafeNormal();
	St->Len = Len;
	St->Half = HalfWidth;
	St->For = .2f;
}

void AElectroCrowd::PutAhead(const FVector& At, const FVector& Dir, int32 N)
{
	const FVector D = FVector(Dir.X, Dir.Y, 0.f).GetSafeNormal(), Side(-D.Y, D.X, 0.f);
	FHitResult Hit;
	int32 Done = 0;
	for (FWalker& W : People)
	{
		const int32 Slot = OpenFirst + Done;
		if (Done >= N || Slot >= Walks.Num())
		{
			break;
		}
		const FVector C = At + D * (600.f + 100.f * Done);
		FElectroPath& P = Walks[Slot];
		P.P = {C - Side * 600.f, C + Side * 600.f};
		for (FVector& Q : P.P)
		{
			if (GetWorld()->LineTraceSingleByChannel(Hit, Q + FVector(0, 0, 300.f), Q - FVector(0, 0, 600.f), ECC_Visibility, GroundQ))
			{
				Q.Z = Hit.ImpactPoint.Z;
			}
		}
		P.Cum = {0.f, FVector::Dist(P.P[0], P.P[1])};
		P.V = 1.f;
		W.Walk = Slot;
		W.S = P.Length() * .5f + (Done % 2 ? 60.f : -60.f);
		W.Dir = Done % 2 ? 1.f : -1.f;
		W.Side = W.Aside = W.EscT = W.Flee = W.Rush = 0.f;
		W.bStuck = false;
		W.bSnap = true;
		W.TurnIn = 0.f;
		W.Comp->SetVisibility(true, true);
		++Done;
	}
	UE_LOG(LogTemp, Display, TEXT("Crowd: %d people put across the van's way ahead"), Done);
}

FVector AElectroCrowd::PushOut(const FVector& P, float R) const
{
	FVector Out = FVector::ZeroVector;
	for (const FWalker& W : People)
	{
		if (!W.Comp->GetVisibleFlag())
		{
			continue;
		}
		const FVector G = P - W.Comp->GetComponentLocation();
		const float D = FVector(G.X, G.Y, 0.f).Size(), Min = R + 30.f;
		if (D < Min && FMath::Abs(G.Z) < 200.f)
		{
			Out += (D > 1.f ? FVector(G.X, G.Y, 0.f) / D : FVector::ForwardVector) * (Min - D);
		}
	}
	return Out;
}
