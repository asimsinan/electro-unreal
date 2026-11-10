#include "ElectroFleet.h"
#include "Engine/OverlapResult.h"
#include "ElectroHUD.h"
#include "ElectroInstances.h"
#include "ElectroStreet.h"
#include "ElectroWorld.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

namespace
{
const double LON0 = 28.95, LAT0 = 41.05;
const double KY = 6371000.0 * PI / 180.0;
const double KX = KY * FMath::Cos(FMath::DegreesToRadians(LAT0));
FVector2D ToWorld(double Lon, double Lat) { return FVector2D((Lon - LON0) * KX * 100.0, -(Lat - LAT0) * KY * 100.0); }

const FLinearColor Colours[] = {FColor(0x2c, 0x4e, 0xe0), FColor(0xe8, 0x59, 0x0c), FColor(0x0e, 0x9f, 0x6e), FColor(0xc2, 0x25, 0x5c),
	FColor(0x70, 0x48, 0xe8), FColor(0xf5, 0x9f, 0x00)};  // cityplay.js's COLORS

// Google's polyline at 1e-6 (the city builder's decode6): (lon, lat)
TArray<FVector2D> Decode6(const FString& S)
{
	TArray<FVector2D> Out;
	int32 i = 0;
	int64 Lat = 0, Lon = 0;
	while (i < S.Len())
	{
		for (int32 k = 0; k < 2; ++k)
		{
			int64 R = 0;
			int32 Sh = 0, B;
			do
			{
				B = int32(S[i++]) - 63;
				R |= int64(B & 31) << Sh;
				Sh += 5;
			} while (B >= 32 && i < S.Len());
			const int64 D = (R & 1) ? ~(R >> 1) : (R >> 1);
			(k ? Lon : Lat) += D;
		}
		Out.Add(FVector2D(Lon / 1e6, Lat / 1e6));
	}
	return Out;
}

TSharedPtr<FJsonObject> ReadJson(const FString& Name)
{
	FString Text;
	TSharedPtr<FJsonObject> J;
	if (FFileHelper::LoadFileToString(Text, *(FPaths::ProjectContentDir() / TEXT("Data") / Name)))
	{
		FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), J);
	}
	return J;
}
}

AElectroFleet::AElectroFleet()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

float AElectroFleet::Ground(const FVector2D& XY, float Last) const
{
	// the road's surface under a route point: traced on the city's triangles from 300 m up, past the trees, lamps and
	// clutter (the instanced props) and never the sea's plane
	FCollisionQueryParams Q(TEXT("ElectroFleet"), true, this);
	for (TActorIterator<AElectroInstances> It(GetWorld()); It; ++It)
	{
		Q.AddIgnoredActor(*It);
	}
	FHitResult Hit;
	for (int32 Try = 0; Try < 4; ++Try)  // past the landmarks too (not the bridge): the Republic Monument stands on the depot's point
	{
		if (!GetWorld()->LineTraceSingleByChannel(Hit, FVector(XY, 30000.f), FVector(XY, -1000.f), ECC_Visibility, Q) || Hit.ImpactPoint.Z <= 150.f)
		{
			return Last;
		}
		const UStaticMeshComponent* C = Cast<UStaticMeshComponent>(Hit.GetComponent());
		const FString Mesh = C && C->GetStaticMesh() ? C->GetStaticMesh()->GetPathName() : FString();
		if (!Mesh.StartsWith(TEXT("/Game/Landmarks/")) || Mesh.Contains(TEXT("bosphorus_bridge")))
		{
			return Hit.ImpactPoint.Z;
		}
		Q.AddIgnoredComponent(C);
	}
	return Last;
}

bool AElectroFleet::Load()
{
	const TSharedPtr<FJsonObject> D = ReadJson(TEXT("istanbul120.json")), G = ReadJson(TEXT("istanbul120.geo.json"));
	if (!D.IsValid() || !G.IsValid())
	{
		UE_LOG(LogElectro, Warning, TEXT("Fleet: Content/Data/istanbul120(.geo).json missing"));
		return false;
	}
	BatteryKwh = D->GetNumberField(TEXT("battery"));
	D->TryGetNumberField(TEXT("consumption"), Consumption);
	for (const TSharedPtr<FJsonValue>& V : D->GetArrayField(TEXT("nodes")))
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		FNode N;
		N.Id = O->GetStringField(TEXT("id"));
		N.Kind = O->GetStringField(TEXT("k"))[0];
		O->TryGetStringField(TEXT("name"), N.Name);
		const FVector2D P = ToWorld(O->GetNumberField(TEXT("lon")), O->GetNumberField(TEXT("lat")));
		N.Pos = FVector(P, 0.f);
		N.Kerb = N.Pos;
		N.Ready = O->GetNumberField(TEXT("ready"));
		N.Due = O->GetNumberField(TEXT("due"));
		Customers += N.Kind == 'c';
		NodeById.Add(N.Id, N);
	}
	const TSharedPtr<FJsonObject> Plan = D->GetArrayField(TEXT("plans"))[0]->AsObject();
	const TArray<TSharedPtr<FJsonValue>>& Legs = G->GetArrayField(TEXT("full"));
	const TArray<TSharedPtr<FJsonValue>>* Tunnels = nullptr;
	G->TryGetArrayField(TEXT("tunnel"), Tunnels);
	const TArray<TSharedPtr<FJsonValue>>& Vs = Plan->GetArrayField(TEXT("vehicles"));
	for (int32 vi = 0; vi < Vs.Num(); ++vi)
	{
		const TSharedPtr<FJsonObject> VO = Vs[vi]->AsObject();
		FVehicle V;
		V.Id = VO->GetStringField(TEXT("id"));
		V.Colour = Colours[vi % UE_ARRAY_COUNT(Colours)];
		VO->TryGetNumberField(TEXT("distance"), V.Km);
		for (const TSharedPtr<FJsonValue>& SV : VO->GetArrayField(TEXT("stops")))
		{
			const TSharedPtr<FJsonObject> S = SV->AsObject();
			FStop St;
			St.Node = S->GetStringField(TEXT("n"));
			St.Arr = S->GetNumberField(TEXT("arr"));
			St.Start = S->GetNumberField(TEXT("start"));
			St.Dep = S->GetNumberField(TEXT("dep"));
			St.Soc = S->GetNumberField(TEXT("soc"));
			St.SocDep = S->GetNumberField(TEXT("socDep"));
			St.Load = S->GetNumberField(TEXT("load"));
			V.Stops.Add(St);
		}
		// the legs: the decoded road line (or a straight line), every 8 m, flagged under ground inside a tunnel's run
		float LastZ = 8000.f;
		if (Roads.Num() == 0)  // where the traffic lanes run, 5 m cells: the depot's legs start and end on a road
		{
			TArray<FElectroPath> Lanes;
			ElectroLoadPaths(TEXT("lanes"), Lanes);
			for (const FElectroPath& Ln : Lanes)
			{
				for (float Along = 0.f; Along < Ln.Length(); Along += 200.f)
				{
					FVector Pt, Dr;
					Ln.At(Along, Pt, Dr);
					Roads.Add(FIntPoint(FMath::FloorToInt(Pt.X / 500.f), FMath::FloorToInt(Pt.Y / 500.f)));
					if (FMath::Fmod(Along, 500.f) < 1.f)
					{
						LaneAt.FindOrAdd(FIntPoint(FMath::FloorToInt(Pt.X / 5000.f), FMath::FloorToInt(Pt.Y / 5000.f))).Add(FVector4f(Pt.X, Pt.Y, Pt.Z, FMath::RadiansToDegrees(FMath::Atan2(Dr.Y, Dr.X))));
					}
				}
			}
		}
		auto OnRoad = [this](const FVector2D& Pt)
		{
			const FIntPoint C(FMath::FloorToInt(Pt.X / 500.f), FMath::FloorToInt(Pt.Y / 500.f));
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
		const TArray<TSharedPtr<FJsonValue>> VLegs = Legs.IsValidIndex(vi) ? Legs[vi]->AsArray() : TArray<TSharedPtr<FJsonValue>>();
		for (int32 k = 0; k < V.Stops.Num(); ++k)
		{
			const FStop& S = V.Stops[k];
			const FNode* N = NodeById.Find(S.Node);
			if (k == 0)
			{
				const FVector2D P(N ? N->Pos.X : 0.0, N ? N->Pos.Y : 0.0);
				LastZ = Ground(P, LastZ);
				V.Samples.Add({S.Dep - .01f, FVector(P, LastZ), 0.f, false});
				continue;
			}
			const FStop& Prev = V.Stops[k - 1];
			TArray<FVector2D> Line;
			TArray<uint8> Seg;
			FString Enc;
			if (VLegs.IsValidIndex(k - 1) && VLegs[k - 1]->TryGetString(Enc) && !Enc.IsEmpty())
			{
				for (const FVector2D& LL : Decode6(Enc))
				{
					Line.Add(ToWorld(LL.X, LL.Y));
				}
				Seg.Init(0, FMath::Max(Line.Num() - 1, 0));
				if (Tunnels && Tunnels->IsValidIndex(vi))
				{
					const TArray<TSharedPtr<FJsonValue>> TV = (*Tunnels)[vi]->AsArray();
					if (TV.IsValidIndex(k - 1))
					{
						for (const TSharedPtr<FJsonValue>& Run : TV[k - 1]->AsArray())
						{
							const TArray<TSharedPtr<FJsonValue>> AB = Run->AsArray();
							for (int32 i = int32(AB[0]->AsNumber()); i < int32(AB[1]->AsNumber()) && i < Seg.Num(); ++i)
							{
								Seg[i] = 1;
							}
						}
					}
				}
			}
			else if (const FNode* A = NodeById.Find(Prev.Node))
			{
				Line = {FVector2D(A->Pos), FVector2D(N ? N->Pos : A->Pos)};
				Seg.Init(0, 1);
			}
			// the depot's point is the square's middle (the monument there): the way out begins, the way back ends, at the
			// first point on a road
			// (U64: only a straight leg (no road line from the routing) is cut there: a routed one begins and ends at the
			// routing's own point on a road (Taksim: the square's southern edge, 41 m from the monument), the same for
			// every van. Cut at the lanes' last point too, since the city's rebuild left that street without lanes, the
			// ways out began 120 m down it and three ways back ended 29 m east of it, the fourth 130 m off: no street
			// joined them, the depot's yard was not laid out and the vans waited scattered, "dağınık duruyor". A
			// straight leg is cut in 2 m steps between its points, not whole points)
			const bool bCut = Enc.IsEmpty();
			if (bCut && k == 1 && Line.Num() > 2 && !OnRoad(Line[0]))
			{
				for (int32 i = 1, Done = 0; i < Line.Num() && !Done; ++i)
				{
					const int32 Steps = FMath::Max(1, FMath::CeilToInt(FVector2D::Distance(Line[i - 1], Line[i]) / 200.f));
					for (int32 st = 1; st <= Steps; ++st)
					{
						const FVector2D Q = FMath::Lerp(Line[i - 1], Line[i], float(st) / Steps);
						if (OnRoad(Q))
						{
							Line.RemoveAt(0, i);
							Seg.RemoveAt(0, FMath::Min(i - 1, Seg.Num()));
							if (st < Steps)
							{
								Line.Insert(Q, 0);
							}
							else if (Seg.Num() > Line.Num() - 1)
							{
								Seg.RemoveAt(0);
							}
							Done = 1;
							break;
						}
					}
				}
			}
			if (bCut && k == V.Stops.Num() - 1 && Line.Num() > 2 && !OnRoad(Line.Last()))
			{
				for (int32 i = Line.Num() - 1, Done = 0; i > 0 && !Done; --i)
				{
					const int32 Steps = FMath::Max(1, FMath::CeilToInt(FVector2D::Distance(Line[i - 1], Line[i]) / 200.f));
					for (int32 st = Steps - 1; st >= 0; --st)
					{
						const FVector2D Q = FMath::Lerp(Line[i - 1], Line[i], float(st) / Steps);
						if (OnRoad(Q))
						{
							Line.SetNum(i);  // (the points up to i - 1, then Q unless it is that point)
							if (st > 0)
							{
								Line.Add(Q);
							}
							Seg.SetNum(FMath::Min(Seg.Num(), Line.Num() - 1));
							Done = 1;
							break;
						}
					}
				}
			}
			// densified, heights traced, distance along
			TArray<FVector> P;
			TArray<uint8> Ug;
			for (int32 i = 0; i < Line.Num(); ++i)
			{
				if (i == 0)
				{
					LastZ = Ground(Line[0], LastZ);
					P.Add(FVector(Line[0], LastZ));
					Ug.Add(0);
					continue;
				}
				const int32 Steps = FMath::Max(1, FMath::CeilToInt(FVector2D::Distance(Line[i - 1], Line[i]) / 800.f));
				for (int32 s = 1; s <= Steps; ++s)
				{
					const FVector2D Q = FMath::Lerp(Line[i - 1], Line[i], float(s) / Steps);
					const bool bUg = s < Steps ? Seg[i - 1] : (Seg[i - 1] && (Seg.IsValidIndex(i) ? Seg[i] : 0));
					if (!bUg)
					{
						LastZ = Ground(Q, LastZ);
					}
					P.Add(FVector(Q, LastZ));
					Ug.Add(bUg);
				}
			}
			TArray<float> Cum = {0.f};
			for (int32 i = 1; i < P.Num(); ++i)
			{
				Cum.Add(Cum.Last() + FVector::Dist(P[i - 1], P[i]));
			}
			const float L = FMath::Max(Cum.Last(), 1.f), A = Prev.Dep, B = S.Arr;
			float Yaw = V.Samples.Num() ? V.Samples.Last().Yaw : 0.f;
			for (int32 i = 0; i < P.Num(); ++i)
			{
				if (i + 1 < P.Num() && Cum[i + 1] - Cum[i] > 50.f)
				{
					Yaw = FMath::RadiansToDegrees(FMath::Atan2(P[i + 1].Y - P[i].Y, P[i + 1].X - P[i].X));
				}
				V.Samples.Add({A + (B - A) * Cum[i] / L, P[i], Yaw, Ug[i] != 0});
				if (i % 5 == 0)
				{
					V.MapLine.Add(FVector2D(P[i]));
				}
			}
			if (P.Num())
			{
				V.Samples.Add({S.Dep, P.Last(), Yaw, false});  // standing at the kerb (service, waiting, charging)
				if (FNode* NN = NodeById.Find(S.Node))
				{
					NN->Kerb = P.Last();
					NN->KerbYaw = Yaw;
					NN->bOnRoute = true;
				}
			}
			if (N && N->Kind == 'c')
			{
				ServiceOf.FindOrAdd(S.Node).Add(FVector4f(vi, S.Arr, S.Start, S.Dep));
			}
			else if (N && N->Kind == 's')
			{
				ChargeOf.FindOrAdd(S.Node).Add(FVector4f(vi, S.Arr, S.Start, S.Dep));
			}
		}
		if (V.Samples.Num() > 1)  // waiting at the depot: where the way out begins
		{
			V.Samples[0].P = V.Samples[1].P;
			V.Samples[0].Yaw = V.Samples[1].Yaw;
		}
		End = FMath::Max(End, V.Stops.Num() ? V.Stops.Last().Arr + 15.f : End);
		Begin = FMath::Min(Begin, V.Stops.Num() ? V.Stops[0].Dep - 5.f : Begin);
		Fleet.Add(MoveTemp(V));
	}
	bYard = PlaceYard();
	// the stations and the depot that no route reaches stand on the ground at their place
	for (TPair<FString, FNode>& N : NodeById)
	{
		if (N.Value.Kerb.Z == 0.f)
		{
			N.Value.Kerb.Z = Ground(FVector2D(N.Value.Pos), 8000.f);
		}
	}
	// the day opens half a minute before the first van leaves the depot (08:30: daylight), playing: the routing
	// starts by itself as the game opens
	First = End;
	for (const FVehicle& V : Fleet)
	{
		First = FMath::Min(First, V.Stops.Num() ? V.Stops[0].Dep : First);
	}
	float Out = First;  // the first van out of its bay
	for (const FVehicle& V : Fleet)
	{
		Out = FMath::Min(Out, V.Samples.Num() ? V.Samples[0].T : Out);
	}
	// (the vans side by side in their bays for the first 45 seconds; Restart opens the day there too)
	Min = Begin = FMath::Clamp(FMath::Min(First - .5f, Out - .75f), Begin, End);
	if (FParse::Param(FCommandLine::Get(), TEXT("DayEnd")))  // (the unattended shots: the day's end, its mission done)
	{
		Min = End;
	}
	FParse::Value(FCommandLine::Get(), TEXT("-PlanMinute="), Min);  // (the unattended shots: a moment of the plan, a charge)
	// the stations' power, from the plan's charging stops (what each charged over how long it took)
	{
		double Kwh = 0.0, Mins = 0.0;
		for (const FVehicle& V : Fleet)
		{
			for (const FStop& S : V.Stops)
			{
				const FNode* N = NodeById.Find(S.Node);
				if (N && N->Kind == 's' && S.Dep - S.Start > 1e-3f && S.SocDep > S.Soc)
				{
					Kwh += S.SocDep - S.Soc;
					Mins += S.Dep - S.Start;
				}
			}
		}
		if (Mins > 0.0)
		{
			ChargeKw = float(Kwh / Mins * 60.0);
		}
		UE_LOG(LogElectro, Display, TEXT("Fleet: %.2f kWh/km, chargers %.0f kW, battery %.1f kWh"), Consumption, ChargeKw, BatteryKwh);
	}
	// the routes' streets: every metre along each van's way, from 3.5 m left of the line to 4 m right of it
	for (const FVehicle& V : Fleet)
	{
		for (int32 k = 1; k < V.Samples.Num(); ++k)
		{
			const FSample& A = V.Samples[k - 1];
			const FSample& B = V.Samples[k];
			const FVector Step = B.P - A.P;
			const float Len = Step.Size2D();
			if (Len < 1.f || Len > 20000.f || A.bUnder)
			{
				continue;
			}
			const FVector Rt = FVector(-Step.Y, Step.X, 0.f) / Len;
			for (float t = 0.f; t <= Len; t += 100.f)
			{
				const FVector P = A.P + Step * (t / Len);
				for (float o = -350.f; o <= 400.f; o += 100.f)
				{
					OnRoute.Add(RouteCell(P + Rt * o));
				}
			}
		}
	}
	return Fleet.Num() > 0;
}

float AElectroFleet::DriveEnergy(float Dt, float MovedCm, bool bParked)
{
	DrivenSoc = FMath::Max(0.f, DrivenSoc - FMath::Abs(MovedCm) / 100000.f * Consumption);
	bDrivenCharging = false;
	if (Fleet.IsValidIndex(Driven) && Fleet[Driven].Comp && bParked && DrivenSoc < BatteryKwh)
	{
		const FVector P = Fleet[Driven].Comp->GetComponentLocation();
		for (const FVector& C : ChargerAt)
		{
			if (FVector::DistSquared2D(C, P) < 900.f * 900.f && FMath::Abs(C.Z - P.Z) < 400.f)
			{
				bDrivenCharging = true;
				DrivenSoc = FMath::Min(BatteryKwh, DrivenSoc + ChargeKw * Dt / 3600.f);
				break;
			}
		}
	}
	return DrivenSoc;
}

float AElectroFleet::SocOf(int32 Vi, float M) const
{
	return Vi == Driven ? DrivenSoc : (Fleet.IsValidIndex(Vi) ? StateOf(Vi, M - Fleet[Vi].Lag).Soc : 0.f);
}

bool AElectroFleet::ChargingNow(int32 Vi, float M) const
{
	return Vi == Driven ? bDrivenCharging : (Fleet.IsValidIndex(Vi) && StateOf(Vi, M - Fleet[Vi].Lag).Status == TEXT("şarjda"));
}

float AElectroFleet::Recharged() const
{
	float K = 0.f;
	for (const FVehicle& V : Fleet)
	{
		for (const FStop& S : V.Stops)
		{
			const FNode* N = NodeById.Find(S.Node);
			K += N && N->Kind == 's' ? FMath::Max(0.f, S.SocDep - S.Soc) : 0.f;
		}
	}
	return K;
}

int32 AElectroFleet::ChargeStops() const
{
	int32 K = 0;
	for (const FVehicle& V : Fleet)
	{
		for (const FStop& S : V.Stops)
		{
			const FNode* N = NodeById.Find(S.Node);
			K += N && N->Kind == 's' ? 1 : 0;
		}
	}
	return K;
}

float AElectroFleet::TotalKm() const
{
	float Km = 0.f;
	for (const FVehicle& V : Fleet)
	{
		Km += V.Km;
	}
	return Km;
}

void AElectroFleet::ClearParked()
{
	// the street props' cars (import_street.py: sedan, hatch, suv, taxi, van) standing on the routes' streets
	static const TSet<FString> Cars = {TEXT("sedan"), TEXT("hatch"), TEXT("suv"), TEXT("taxi"), TEXT("van")};
	int32 Gone = 0;
	for (TActorIterator<AElectroInstances> It(GetWorld()); It; ++It)
	{
		TArray<UInstancedStaticMeshComponent*> Comps;
		It->GetComponents(Comps);
		for (UInstancedStaticMeshComponent* C : Comps)
		{
			if (!C->GetStaticMesh() || !Cars.Contains(C->GetStaticMesh()->GetName()))
			{
				continue;
			}
			TArray<int32> Out;
			for (int32 i = 0; i < C->GetInstanceCount(); ++i)
			{
				FTransform T;
				C->GetInstanceTransform(i, T, true);
				if (OnRoute.Contains(RouteCell(T.GetLocation())))
				{
					Out.Add(i);
				}
			}
			if (Out.Num())
			{
				C->RemoveInstances(Out);
				Gone += Out.Num();
			}
		}
	}
	UE_LOG(LogElectro, Display, TEXT("Fleet: %d parked cars off the routes' streets"), Gone);
}

bool AElectroFleet::PlaceYard()
{
	const int32 N = Fleet.Num();
	FNode* Depot = NodeById.Find(TEXT("0"));
	if (!Depot || N == 0)
	{
		return false;
	}
	for (const FVehicle& V : Fleet)
	{
		if (V.Samples.Num() < 3)
		{
			return false;
		}
	}
	const FVector Point = Fleet[0].Samples.Last().P;  // where the ways back end: the depot's point, on a road
	FCollisionQueryParams Q(TEXT("ElectroYard"), true, this);
	FHitResult Hit;
	// what is first under a point, from 5 m over Z to 4 m under: the ground, or a prop, a wall, a car on it
	auto Top = [&](const FVector2D& P, float Z, float& Zt)
	{
		if (!GetWorld()->LineTraceSingleByChannel(Hit, FVector(P, Z + 500.f), FVector(P, Z - 400.f), ECC_Visibility, Q))
		{
			return false;
		}
		Zt = Hit.ImpactPoint.Z;
		return true;
	};
	// a way a van can take: each point on ground within 40 cm of the one before (a kerb, not steps or a wall), nothing
	// between them at 0.6 or 1.2 m; the points put on that ground
	auto Drivable = [&](TArray<FVector>& P)
	{
		for (int32 k = 1; k < P.Num(); ++k)
		{
			float Zt;
			if (!Top(FVector2D(P[k]), P[k - 1].Z, Zt) || FMath::Abs(Zt - P[k - 1].Z) > 40.f)
			{
				return false;
			}
			P[k].Z = Zt;
			for (const float Up : {60.f, 120.f})
			{
				if (GetWorld()->LineTraceSingleByChannel(Hit, P[k - 1] + FVector(0, 0, Up), P[k] + FVector(0, 0, Up), ECC_Visibility, Q))
				{
					return false;
				}
			}
		}
		return true;
	};
	// a smooth way from A (going Da) to B (going Db): a cubic curve, a point every 2 m
	auto Curve = [](const FVector& A, const FVector& Da, const FVector& B, const FVector& Db)
	{
		const float L = FVector::Dist2D(A, B) / 3.f;
		const int32 Steps = FMath::Max(2, FMath::CeilToInt(3.f * L / 200.f));
		TArray<FVector> P;
		for (int32 k = 0; k <= Steps; ++k)
		{
			const float T = float(k) / Steps, U = 1.f - T;
			P.Add(U * U * U * A + 3.f * U * U * T * (A + Da * L) + 3.f * U * T * T * (B - Db * L) + T * T * T * B);
		}
		return P;
	};
	auto YawOf = [](const FVector& A, const FVector& B) { return FMath::RadiansToDegrees(FMath::Atan2(B.Y - A.Y, B.X - A.X)); };
	// from the point to each way out's start (the plan's first point on a road; the routing's own snap, here 130 m off
	// along a street between houses): along a way back that passes the start within 15 m, the other way round
	TArray<TArray<FVector>> Links;
	for (int32 i = 0; i < N; ++i)
	{
		const FVector Start = Fleet[i].Samples[1].P;
		const float Reach = 3.f * FVector::Dist2D(Point, Start) + 5000.f;
		TArray<FVector> Link;
		if (FVector::Dist2D(Point, Start) < 1500.f)  // (U64: the way out begins where the ways back end: straight there)
		{
			Links.Add({Point, Start});
			continue;
		}
		for (const FVehicle& W : Fleet)
		{
			const TArray<FSample>& S = W.Samples;
			int32 Best = -1;
			float Near = 1500.f, Along = 0.f;
			for (int32 m = S.Num() - 1; m > 0 && Along < Reach; --m)
			{
				Along += FVector::Dist2D(S[m].P, S[m - 1].P);
				if (FVector::Dist2D(S[m - 1].P, Start) < Near)
				{
					Near = FVector::Dist2D(S[m - 1].P, Start);
					Best = m - 1;
				}
			}
			if (Best >= 0 && (Link.Num() == 0 || S.Num() - Best < Link.Num()))
			{
				Link.Reset();
				for (int32 m = S.Num() - 1; m >= Best; --m)
				{
					if (Link.Num() == 0 || FVector::Dist2D(Link.Last(), S[m].P) > 50.f)
					{
						Link.Add(S[m].P);
					}
				}
			}
		}
		if (Link.Num() < 2)
		{
			UE_LOG(LogElectro, Warning, TEXT("Fleet: no street from the depot's point to %s's way out"), *Fleet[i].Id);
			return false;
		}
		Links.Add(MoveTemp(Link));
	}
	// the yard: on the street's level near the point (12 to 60 m off), its bays side by side (Pitch apart, 8 m long)
	// facing the point, all on flat open ground (within 30 cm: no prop, no step), none on a traffic lane's 5 m cell;
	// out of each bay a curve to the point, and back into it (nose in) from the point, clear. The nearest such place
	const float Pitch = 340.f, Depth = 400.f;
	auto Fits = [&](const FVector2D& C, float Z, const FVector& Fwd, const FVector& Side)
	{
		const float Half = N * Pitch * .5f;
		for (float U = -Depth; U <= Depth + 1.f; U += 200.f)
		{
			for (float W = -Half; W <= Half + 1.f; W += 170.f)
			{
				const FVector2D P = C + FVector2D(Fwd) * U + FVector2D(Side) * W;
				float Zt;
				if (!Top(P, Z, Zt) || FMath::Abs(Zt - Z) > 30.f || Roads.Contains(FIntPoint(FMath::FloorToInt(P.X / 500.f), FMath::FloorToInt(P.Y / 500.f))))
				{
					return false;
				}
			}
		}
		return true;
	};
	auto Mins = [](float Cm, float Speed) { return Cm / Speed / 60.f; };  // plan minutes over Cm at Speed cm/s
	for (float R = 1200.f; R <= 6000.f; R += 300.f)
	{
		for (float A = 0.f; A < 360.f; A += 10.f)
		{
			const FVector2D C = FVector2D(Point) + FVector2D(FMath::Cos(FMath::DegreesToRadians(A)), FMath::Sin(FMath::DegreesToRadians(A))) * R;
			const FVector Fwd(FVector2D(FVector2D(Point) - C).GetSafeNormal(), 0.f);
			const FVector Side(-Fwd.Y, Fwd.X, 0.f);
			float Z;
			if (!Top(C, Ground(C, Point.Z), Z) || FMath::Abs(Z - Point.Z) > 200.f || !Fits(C, Z, Fwd, Side))
			{
				continue;
			}
			// (U71: and nothing standing in any bay, a van's box from 40 cm up: the ground's samples every 2 m had let a
			// litter bin stand in one, inside the van parked there)
			bool bClear = true;
			for (int32 i = 0; i < N && bClear; ++i)
			{
				const FVector Bay(C + FVector2D(Side) * ((i - (N - 1) * .5f) * Pitch), Z);
				TArray<FOverlapResult> Ov;
				GetWorld()->OverlapMultiByChannel(Ov, Bay + FVector(0, 0, 115.f), FRotator(0.f, YawOf(FVector::ZeroVector, Fwd), 0.f).Quaternion(),
					ECC_Visibility, FCollisionShape::MakeBox(FVector(225.f, 105.f, 75.f)), Q);
				for (const FOverlapResult& O : Ov)
				{
					bClear = bClear && !(O.bBlockingHit && Cast<AElectroInstances>(O.GetActor()));  // (the street's things; the ground: Fits)
				}
			}
			if (!bClear)
			{
				continue;
			}
			TArray<TArray<FVector>> Outs, Ins;
			bool bOk = true;
			for (int32 i = 0; i < N && bOk; ++i)
			{
				const FVector Bay(C + FVector2D(Side) * ((i - (N - 1) * .5f) * Pitch), Z);
				const TArray<FVector>& L = Links[i];
				const FSample& E = Fleet[i].Samples.Last();
				// (the way's own heading where the link has none: it begins at the point itself)
				const FVector Dl = FVector::Dist2D(L[0], L[1]) > 50.f ? (L[1] - L[0]).GetSafeNormal2D() : FRotator(0.f, Fleet[i].Samples[1].Yaw, 0.f).Vector();
				Outs.Add(Curve(Bay, Fwd, Point, Dl));
				Ins.Add(Curve(E.P, FRotator(0.f, E.Yaw, 0.f).Vector(), Bay, -Fwd));
				bOk = Drivable(Outs.Last()) && Drivable(Ins.Last());
			}
			if (!bOk)
			{
				continue;
			}
			const float YawF = YawOf(FVector::ZeroVector, Fwd);
			for (int32 i = 0; i < N; ++i)
			{
				FVehicle& V = Fleet[i];
				// out: standing in the bay, the curve to the point (11 km/h), the street to the way's start (22 km/h),
				// there when the timetable leaves it
				TArray<FVector> Way = Outs[i];
				const int32 InYard = Way.Num() - 1;
				Way.Pop();
				Way.Append(Links[i]);
				TArray<FSample> Head;
				Head.SetNum(Way.Num());
				float T = V.Samples[1].T;
				Head.Last() = {T, Way.Last(), V.Samples[1].Yaw, false, false};
				for (int32 k = Way.Num() - 2; k >= 0; --k)
				{
					T -= Mins(FVector::Dist2D(Way[k], Way[k + 1]), k < InYard ? 300.f : 600.f);
					Head[k] = {T, Way[k], k == 0 ? YawF : YawOf(Way[k], Way[k + 1]), false, k < InYard};
				}
				Head.Pop();  // (the way's start: the timetable's own sample)
				V.Samples.RemoveAt(0);
				V.Samples.Insert(Head, 0);
				// back: from the way's end along the curve into the bay, nose in
				const TArray<FVector>& I = Ins[i];
				T = V.Samples.Last().T;
				for (int32 k = 1; k < I.Num(); ++k)
				{
					T += Mins(FVector::Dist2D(I[k - 1], I[k]), 300.f);
					V.Samples.Add({T, I[k], k + 1 < I.Num() ? YawOf(I[k], I[k + 1]) : YawF + 180.f, false, true});
				}
				End = FMath::Max(End, T + 1.f);
			}
			YardAt = FVector(C, Z);
			YardFwd = Fwd;
			Depot->Kerb = YardAt;
			Depot->KerbYaw = YawF;
			UE_LOG(LogElectro, Display, TEXT("Fleet: the depot's yard at %s, %.0f m from the point, %d bays"), *YardAt.ToString(), R / 100.f, N);
			return true;
		}
	}
	UE_LOG(LogElectro, Warning, TEXT("Fleet: no place for the depot's yard (the vans wait on the street)"));
	return false;
}

void AElectroFleet::PaintYard()
{
	// the bays' lines, white paint (12 cm wide, 7.5 m long) between and either side of the bays, and one across their
	// backs; in pieces of about a metre, each on the ground under its middle (the square slopes)
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UMaterialInterface* Paint = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (!Cube)
	{
		return;
	}
	UMaterialInstanceDynamic* White = Paint ? UMaterialInstanceDynamic::Create(Paint, this) : nullptr;
	if (White)
	{
		White->SetVectorParameterValue(TEXT("Color"), FLinearColor(.85f, .85f, .82f));
	}
	const int32 N = Fleet.Num();
	const FVector Side(-YardFwd.Y, YardFwd.X, 0.f);
	const float Yaw = FMath::RadiansToDegrees(FMath::Atan2(YardFwd.Y, YardFwd.X));
	FCollisionQueryParams Q(TEXT("ElectroYard"), true, this);
	auto Piece = [&](const FVector& Mid, float Length, float Turn)
	{
		FHitResult Hit;
		FVector At = Mid;
		if (GetWorld()->LineTraceSingleByChannel(Hit, Mid + FVector(0, 0, 200.f), Mid - FVector(0, 0, 200.f), ECC_Visibility, Q))
		{
			At.Z = Hit.ImpactPoint.Z;
		}
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetStaticMesh(Cube);
		C->SetupAttachment(RootComponent);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		if (White)
		{
			C->SetMaterial(0, White);
		}
		C->RegisterComponent();
		C->SetWorldLocationAndRotation(At + FVector(0, 0, 1.f), FRotator(0.f, Yaw + Turn, 0.f));
		C->SetWorldScale3D(FVector(Length / 100.f, .12f, .03f));
	};
	auto Line = [&](const FVector& Mid, float Length, float Turn)
	{
		const FVector Dir = FRotator(0.f, Yaw + Turn, 0.f).Vector();
		const int32 Pieces = FMath::Max(1, FMath::RoundToInt(Length / 100.f));
		for (int32 k = 0; k < Pieces; ++k)
		{
			Piece(Mid + Dir * (Length * ((k + .5f) / Pieces - .5f)), Length / Pieces + 2.f, Turn);
		}
	};
	for (int32 k = 0; k <= N; ++k)
	{
		Line(YardAt + Side * ((k - N * .5f) * 340.f) - YardFwd * 25.f, 750.f, 0.f);
	}
	Line(YardAt - YardFwd * 400.f, N * 340.f + 12.f, 90.f);
}

void AElectroFleet::BeginPlay()
{
	Super::BeginPlay();
	if (FString(FCommandLine::Get()).Contains(TEXT("-Hour=")))  // an hour asked for on the command line holds the sun there
	{
		bClock = false;
	}
	if (!Load())
	{
		return;
	}
	if (bYard)
	{
		PaintYard();
	}
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	for (int32 vi = 0; vi < Fleet.Num(); ++vi)
	{
		FVehicle& V = Fleet[vi];
		V.Comp = NewObject<UStaticMeshComponent>(this);
		V.Comp->SetStaticMesh(TruckMeshes.IsValidIndex(vi) ? TruckMeshes[vi].Get() : Cube);
		if (!TruckMeshes.IsValidIndex(vi))
		{
			V.Comp->SetWorldScale3D(FVector(4.8f, 2.f, 2.2f));  // no model: a box of a van's size
		}
		V.Comp->SetupAttachment(RootComponent);
		V.Comp->SetMobility(EComponentMobility::Movable);
		V.Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		V.Comp->RegisterComponent();
		ShowCab(V.Comp, false);
		// the wheels, each on a hub at its centre (the model's wheels pivot at the van's origin)
		for (int32 w = 0; w < 4; ++w)
		{
			UStaticMesh* WM = WheelMeshes.IsValidIndex(vi * 4 + w) ? WheelMeshes[vi * 4 + w].Get() : nullptr;
			if (!WM)
			{
				continue;
			}
			const FBox B = WM->GetBoundingBox();
			USceneComponent* Hub = NewObject<USceneComponent>(this);
			Hub->SetMobility(EComponentMobility::Movable);
			Hub->SetupAttachment(V.Comp);
			Hub->SetRelativeLocation(B.GetCenter());
			Hub->RegisterComponent();
			UStaticMeshComponent* Wh = NewObject<UStaticMeshComponent>(this);
			Wh->SetStaticMesh(WM);
			Wh->SetMobility(EComponentMobility::Movable);
			Wh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Wh->SetupAttachment(Hub);
			Wh->SetRelativeLocation(-B.GetCenter());
			Wh->RegisterComponent();
			V.Hubs.Add(Hub);
			V.Radius = FMath::Max(B.GetExtent().Z, 10.f);
		}
		// the headlamps: two spots ahead and a little down, lit at night (no shadows: four vans, cheap)
		for (const float Side : {-70.f, 70.f})
		{
			USpotLightComponent* L = NewObject<USpotLightComponent>(this);
			L->SetMobility(EComponentMobility::Movable);
			L->SetupAttachment(V.Comp);
			L->SetRelativeLocationAndRotation(FVector(300.f, Side, 80.f), FRotator(-6.f, 0.f, 0.f));
			L->SetIntensityUnits(ELightUnits::Lumens);
			L->SetIntensity(1800.f);
			L->SetAttenuationRadius(4500.f);
			L->SetInnerConeAngle(16.f);
			L->SetOuterConeAngle(32.f);
			L->SetLightColor(FLinearColor(1.f, .95f, .85f));
			L->SetCastShadows(false);
			L->SetVisibility(false);
			L->RegisterComponent();
			V.Heads.Add(L);
		}
		// the tail lamps' own material instance: their brake light
		int32 TailSlot = V.Comp->GetMaterialIndex(TEXT("trk_tail"));
		if (TailSlot == INDEX_NONE)  // (U62.7: the photo-textured van's lamps are in its body's material)
		{
			TailSlot = V.Comp->GetMaterialIndex(TEXT("trk_body"));
		}
		if (TailSlot != INDEX_NONE)
		{
			V.Tail = V.Comp->CreateDynamicMaterialInstance(TailSlot);
		}
		// the route: a ribbon of thin boxes 60 cm wide along the street, 15 cm over it, in the vehicle's colour (not in
		// the tunnels)
		if (Cube && RouteMaterial)
		{
			UInstancedStaticMeshComponent* R = NewObject<UInstancedStaticMeshComponent>(this);
			R->SetStaticMesh(Cube);
			UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(RouteMaterial, this);
			M->SetVectorParameterValue(TEXT("Color"), V.Colour);
			R->SetMaterial(0, M);
			R->SetupAttachment(RootComponent);
			R->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			R->SetCastShadow(false);
			R->bAffectDistanceFieldLighting = false;
			R->RegisterComponent();
			TArray<FTransform> Xf;
			for (int32 i = 1; i < V.Samples.Num(); ++i)
			{
				const FSample& A = V.Samples[i - 1];
				const FSample& B = V.Samples[i];
				const float Len = FVector::Dist(A.P, B.P);
				if (A.bUnder || B.bUnder || Len < 1.f || Len > 3000.f)
				{
					continue;
				}
				const FVector Mid = (A.P + B.P) * .5f + FVector(0, 0, 15.f);
				Xf.Add(FTransform((B.P - A.P).Rotation(), Mid, FVector(Len / 100.f, .6f, .04f)));
			}
			R->AddInstances(Xf, false, true);
		}
	}
	UE_LOG(LogElectro, Display, TEXT("Fleet: %d vehicles, %d nodes, minutes %.0f to %.0f"), Fleet.Num(), NodeById.Num(), Begin, End);
	PlaceChargers();
	MakeMarkers();
}

void AElectroFleet::MakeMarkers()
{
	UStaticMesh* Pin = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/UI/Pins/pin/StaticMeshes/pin.pin"));
	UStaticMesh* RingMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/UI/Pins/ring/StaticMeshes/ring.ring"));
	if (!Pin)
	{
		return;
	}
	int32 k = 0;
	for (const TPair<FString, FNode>& N : NodeById)
	{
		FMarker M;
		M.Node = N.Key;
		M.Kind = N.Value.Kind;
		for (int32 v = 0; v < Fleet.Num() && M.Kind == 'c' && M.Van < 0; ++v)
		{
			for (const FStop& St : Fleet[v].Stops)
			{
				if (St.Node == N.Key)
				{
					M.Van = v;
					break;
				}
			}
		}
		M.At = (N.Value.Kerb.Z != 0.f ? N.Value.Kerb : N.Value.Pos) + FVector(0, 0, 300.f);
		M.Phase = (k++ % 17) * .37f;
		M.Comp = NewObject<UStaticMeshComponent>(this);
		M.Comp->SetStaticMesh(Pin);
		M.Comp->SetMobility(EComponentMobility::Movable);
		M.Comp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		M.Comp->SetCastShadow(false);
		M.Comp->bAffectDistanceFieldLighting = false;
		M.Comp->SetupAttachment(RootComponent);
		M.Comp->RegisterComponent();
		M.Comp->SetWorldLocation(M.At);
		M.Face = M.Comp->CreateDynamicMaterialInstance(M.Comp->GetMaterialIndex(TEXT("pin_face")));
		M.Body = M.Comp->CreateDynamicMaterialInstance(M.Comp->GetMaterialIndex(TEXT("pin_body")));
		Markers.Add(M);
	}
	if (RingMesh)
	{
		Ring = NewObject<UStaticMeshComponent>(this);
		Ring->SetStaticMesh(RingMesh);
		Ring->SetMobility(EComponentMobility::Movable);
		Ring->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Ring->SetCastShadow(false);
		Ring->SetupAttachment(RootComponent);
		Ring->RegisterComponent();
		Ring->SetVisibility(false);
	}
	const FNode* Depot = NodeById.Find(TEXT("0"));
	UE_LOG(LogElectro, Display, TEXT("Fleet: %d markers (the depot's at %s)"), Markers.Num(), Depot ? *Depot->Kerb.ToString() : TEXT("-"));
}

void AElectroFleet::UpdateMarkers(float DeltaSeconds)
{
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager || Markers.Num() == 0)
	{
		return;
	}
	const FVector Cam = PC->PlayerCameraManager->GetCameraLocation();
	const float T = GetWorld()->GetTimeSeconds();
	// the kinds' faces and colours: the depot navy, a charger green (brighter while a van charges there), a delivery
	// point blue waiting, orange being served, green delivered (smaller)
	static const TCHAR* Names[5] = {TEXT("depot"), TEXT("charger"), TEXT("customer"), TEXT("serving"), TEXT("delivered")};
	if (Faces.Num() == 0)
	{
		for (int32 i = 0; i < 5; ++i)
		{
			Faces.Add(LoadObject<UTexture>(nullptr, *FString::Printf(TEXT("/Game/UI/Pins/T_face_%s.T_face_%s"), Names[i], Names[i])));
		}
	}
	static const FLinearColor Tints[5] = {FLinearColor(.02f, .04f, .16f), FLinearColor(.03f, .55f, .2f), FLinearColor(.05f, .25f, .85f), FLinearColor(.95f, .35f, .03f), FLinearColor(.06f, .5f, .16f)};
	// driving (U60): the driven van's customers as ever, its next stop bigger; the other vans' faint and small (a
	// driver stopped at another van's blue pin and waited: nothing to hand over there)
	const FNode* Goal = DriverGoal();
	for (FMarker& M : Markers)
	{
		const TCHAR State = M.Kind == 'c' ? CustomerState(M.Node, Min) : M.Kind;
		const int32 Look = M.Kind == 'd' ? 0 : M.Kind == 's' ? 1 : State == 'd' ? 4 : State == 's' ? 3 : 2;
		const bool bOther = Fleet.IsValidIndex(Driven) && M.Kind == 'c' && M.Van != Driven;
		if (M.Shown != TCHAR('0' + Look + (bOther ? 10 : 0)))
		{
			M.Shown = TCHAR('0' + Look + (bOther ? 10 : 0));
			if (M.Face && Faces[Look])
			{
				M.Face->SetTextureParameterValue(TEXT("Face"), Faces[Look]);
			}
			if (M.Body)
			{
				M.Body->SetVectorParameterValue(TEXT("Color"), bOther ? FLinearColor(.16f, .17f, .2f) : Tints[Look]);
			}
		}
		const float D = FVector::Dist(M.At, Cam);
		const bool bShow = D < 400000.f && D > 600.f;
		M.Comp->SetVisibility(bShow);
		if (!bShow)
		{
			continue;
		}
		// twice its model near by (a 2.2 m head, 5 m high), growing from 60 m off so it stays in sight; the delivered
		// ones smaller, the depot bigger
		const bool bGoal = Goal && Goal->Id == M.Node;
		const float Scale = FMath::Clamp(D / 3000.f, 2.f, 40.f) * (Look == 4 ? .7f : Look == 0 ? 1.4f : 1.f) * (bOther ? .5f : bGoal ? 1.35f : 1.f);
		const float Bob = FMath::Sin(T * 2.f + M.Phase) * 25.f * Scale;
		M.Comp->SetWorldLocationAndRotation(M.At + FVector(0, 0, Bob + (Scale - 2.f) * 120.f), FRotator(0.f, FMath::Fmod(T * 70.f + M.Phase * 57.f, 360.f), 0.f));
		M.Comp->SetWorldScale3D(FVector(Scale));
	}
	// the ring: where the driven van goes next (the plan's next stop), its colour the next stop's kind
	if (Ring)
	{
		const FNode* N = DriverGoal();  // (the player's round: the next stop to do)
		Ring->SetVisibility(N != nullptr);
		if (N)
		{
			const FVector At = N->Kerb.Z != 0.f ? N->Kerb : N->Pos;
			Ring->SetWorldLocation(FVector(At.X, At.Y, Ground(FVector2D(At), At.Z) + 5.f));
			const float Pulse = 1.f + .06f * FMath::Sin(T * 3.f);
			Ring->SetWorldScale3D(FVector(Pulse, Pulse, 1.f));
		}
	}
}

void AElectroFleet::UpdateGuide()
{
	const bool bOn = Fleet.IsValidIndex(Driven) && Fleet[Driven].Comp && Fleet[Driven].Samples.Num() > 1;
	if (!bOn)
	{
		if (bGuideShown)
		{
			for (UStaticMeshComponent* A : Arrows)
			{
				A->SetVisibility(false);
			}
			bGuideShown = false;
		}
		GuideAt = -1;
		return;
	}
	constexpr int32 Count = 18;
	constexpr float Lead = 1000.f, Gap = 900.f, Aside = 140.f;  // the first 10 m ahead of the van's middle, every 9 m, in its lane
	if (Arrows.Num() == 0)
	{
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/UI/Pins/arrow/StaticMeshes/arrow.arrow"));
		if (!Mesh)
		{
			return;
		}
		for (int32 a = 0; a < Count; ++a)
		{
			UStaticMeshComponent* A = NewObject<UStaticMeshComponent>(this);
			A->SetStaticMesh(Mesh);
			A->SetMobility(EComponentMobility::Movable);
			A->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			A->SetCastShadow(false);
			A->SetupAttachment(RootComponent);
			A->RegisterComponent();
			A->SetWorldScale3D(FVector(1.6f));  // (1.8 m long, 2.7 m across)
			UMaterialInstanceDynamic* Look = A->CreateDynamicMaterialInstance(0);
			Arrows.Add(A);
			ArrowLooks.Add(Look);
		}
	}
	const FVehicle& V = Fleet[Driven];
	const TArray<FSample>& S = V.Samples;
	const FVector Van = V.Comp->GetComponentLocation();
	// where along its route it is: first where its timetable had it when taken, then the nearest stretch a little
	// back or ahead (2.4 km), if within 40 m (further off the route it keeps the last)
	if (GuideAt < 0)
	{
		const float Tv = Min - V.Lag;
		GuideAt = 0;
		while (GuideAt + 2 < S.Num() && S[GuideAt + 1].T <= Tv)
		{
			++GuideAt;
		}
	}
	// the player's next stop: where the route reaches its kerb, ahead (none: on along the route); the van's place on
	// the route sought no further than it (the route passing near again later had taken the guide past the stop)
	int32 Stop = S.Num() - 1;
	FVector GoalAt = FVector::ZeroVector;
	if (const FNode* Goal = DriverGoal())
	{
		const FVector G = Goal->Kerb.Z != 0.f ? Goal->Kerb : Goal->Pos;
		GoalAt = G;
		for (int32 k = GuideAt + 1; k < S.Num(); ++k)
		{
			if (FVector::Dist2D(S[k].P, G) < 100.f)
			{
				Stop = k;
				break;
			}
		}
	}
	int32 Best = GuideAt;
	float Near = 4000.f;
	FVector Proj = S[GuideAt].P;
	for (int32 k = FMath::Max(0, GuideAt - 20); k + 1 < FMath::Min(S.Num(), FMath::Min(GuideAt + 300, Stop + 1)); ++k)
	{
		const FVector C = FMath::ClosestPointOnSegment(Van, S[k].P, S[k + 1].P);
		if (FVector::Dist2D(C, Van) < Near)
		{
			Near = FVector::Dist2D(C, Van);
			Best = k;
			Proj = C;
		}
	}
	GuideAt = Best;
	GuideStop = Stop;
	bGuideOnRoute = Near < 4000.f;
	// how far to the stop along the route, and the first turn on the way: where the road's heading 15 m on differs from
	// its heading coming in by more than 35 degrees (UE's yaw: more is to the right)
	{
		float Run = FVector::Dist2D(Proj, S[FMath::Min(GuideAt + 1, Stop)].P);
		TurnCm = -1.f;
		TurnDir = 0;
		for (int32 k = GuideAt + 1; k < Stop; ++k)
		{
			if (TurnCm < 0.f && k > GuideAt + 1 && FVector::Dist2D(S[k - 1].P, S[k].P) > 50.f)
			{
				int32 m = k + 1;
				while (m < Stop && FVector::Dist2D(S[k].P, S[m].P) < 1500.f)
				{
					++m;
				}
				const FVector In = S[k].P - S[k - 1].P, Out = S[FMath::Min(m, Stop)].P - S[k].P;
				const float Delta = FMath::FindDeltaAngleDegrees(FMath::RadiansToDegrees(FMath::Atan2(In.Y, In.X)), FMath::RadiansToDegrees(FMath::Atan2(Out.Y, Out.X)));
				if (FMath::Abs(Delta) > 35.f && Out.Size2D() > 300.f)
				{
					TurnCm = Run;
					TurnDir = Delta > 0.f ? 1 : -1;
				}
			}
			Run += FVector::Dist2D(S[k].P, S[k + 1].P);
		}
		GoalCm = Run;
		if (!bGuideOnRoute && GoalAt != FVector::ZeroVector)  // (U62.19: off the route, over 40 m: as the crow flies; along the
		{                                             // route the distance from its last place on it had stood still)
			GoalCm = FVector::Dist2D(Van, GoalAt);
			TurnCm = -1.f;
			TurnDir = 0;
		}
	}
	// a point so far along the route from the van's own place on it (the stop's at most); false past the stop
	auto Along = [&](float D, FVector& Out, bool& bUnder)
	{
		FVector From = Proj;
		for (int32 k = GuideAt; k < Stop; ++k)
		{
			const float L = FVector::Dist(From, S[k + 1].P);
			if (D <= L)
			{
				Out = From + (S[k + 1].P - From) * (L > 1.f ? D / L : 0.f);
				bUnder = S[k].bUnder || S[k + 1].bUnder;
				return true;
			}
			D -= L;
			From = S[k + 1].P;
		}
		Out = S[Stop].P;
		bUnder = S[Stop].bUnder;
		return false;
	};
	const float Now = GetWorld()->GetTimeSeconds();
	for (int32 a = 0; a < Arrows.Num(); ++a)
	{
		const float D = Lead + a * Gap;
		FVector P, Back, Ahead;
		bool bUnder = false, bU2 = false;
		const bool bShow = Along(D, P, bUnder) && !bUnder;
		UStaticMeshComponent* A = Arrows[a];
		A->SetVisibility(bShow);
		if (!bShow)
		{
			continue;
		}
		// its heading from 3 m behind to 3 m ahead (it turns with the road through a corner), its tilt the road's
		Along(D - 300.f, Back, bU2);
		Along(D + 300.f, Ahead, bU2);
		const FVector Dir = Ahead - Back;
		const float Yaw = FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X));
		const float Pitch = FMath::RadiansToDegrees(FMath::Atan2(Dir.Z, FMath::Max(Dir.Size2D(), 1.f)));
		// flat along the road (tilted with it), 25 cm over it: over the routes' ribbons (15 cm), clear of a crest's rise
		const FVector Lane = P + FRotator(0.f, Yaw + 90.f, 0.f).Vector() * Aside;
		A->SetWorldLocationAndRotation(FVector(Lane.X, Lane.Y, Ground(FVector2D(Lane), P.Z) + 25.f), FRotator(Pitch, Yaw, 0.f));
		if (UMaterialInstanceDynamic* Look = ArrowLooks[a])
		{
			// the near ones full, fading off ahead; a bright pulse running forward along the row
			Look->SetVectorParameterValue(TEXT("Color"), V.Colour);
			Look->SetScalarParameterValue(TEXT("Fade"), FMath::Clamp(1.f - .03f * a, .55f, 1.f) * FMath::Clamp((D - 700.f) / 400.f, 0.f, 1.f));
			Look->SetScalarParameterValue(TEXT("Glow"), 1.f + 1.6f * FMath::Pow(FMath::Max(0.f, FMath::Sin(Now * 4.f - a * .55f)), 6.f));
		}
	}
	bGuideShown = true;
}

void AElectroFleet::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// -VanStats (U76): once a second, the pairs of vans in sight whose bodies overlap, and the driven van in a car
	static const bool bVanStats = FParse::Param(FCommandLine::Get(), TEXT("VanStats"));
	if (bVanStats)
	{
		static float At = 0.f;
		static int32 Secs = 0, PairSecs = 0, CarSecs = 0;
		At += DeltaSeconds;
		if (At >= 1.f)
		{
			At = 0.f;
			++Secs;
			auto Body = [&](int32 i)
			{
				FElectroBody B;
				B.Mid = Fleet[i].Comp->GetComponentLocation();
				B.Fwd = FRotator(0.f, Fleet[i].Comp->GetComponentRotation().Yaw, 0.f).Vector();
				B.HalfLen = 215.f;
				B.HalfW = 100.f;
				return B;
			};
			FString Who;
			int32 Pairs = 0;
			for (int32 i = 0; i < Fleet.Num(); ++i)
			{
				for (int32 j = i + 1; j < Fleet.Num(); ++j)
				{
					if (Fleet[i].Comp && Fleet[j].Comp && Fleet[i].Comp->IsVisible() && Fleet[j].Comp->IsVisible() && ElectroBodiesOverlap(Body(i), Body(j)))
					{
						++Pairs;
						Who += FString::Printf(TEXT(" %d%s-%d%s"), i, i == Driven ? TEXT("(driven)") : Fleet[i].bMoving ? TEXT("(moving)") : TEXT("(standing)"),
							j, j == Driven ? TEXT("(driven)") : Fleet[j].bMoving ? TEXT("(moving)") : TEXT("(standing)"));
					}
				}
			}
			int32 InCar = 0;
			if (Fleet.IsValidIndex(Driven) && Fleet[Driven].Comp)
			{
				for (TActorIterator<AElectroTraffic> It(GetWorld()); It; ++It)
				{
					TArray<FElectroBody> Near;
					It->CarBodies(Fleet[Driven].Comp->GetComponentLocation(), 800.f, Near);
					for (const FElectroBody& Bd : Near)
					{
						InCar += ElectroBodiesOverlap(Body(Driven), Bd) ? 1 : 0;
					}
				}
			}
			PairSecs += Pairs;
			CarSecs += InCar;
			UE_LOG(LogTemp, Display, TEXT("VanStats: second %d, van pairs overlapping %d (sum %d), the driven van in cars %d (sum %d)%s"), Secs, Pairs, PairSecs, InCar, CarSecs, *Who);
		}
	}
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	const AElectroHUD* Hud = PC ? Cast<AElectroHUD>(PC->GetHUD()) : nullptr;
	if (!bParkedCleared)
	{
		bParkedCleared = true;
		ClearParked();
	}
	if (bPlaying && !(Hud && Hud->IsLoading()))  // the day starts when the loading screen lifts
	{
		Min += DeltaSeconds * Rate;
		if (Min >= End)  // the last van is back (its waits made up): the day stands still at its end (R: again), not round again by itself
		{
			Min = End;
			// (and the player's own round, if they are on one: the day is not done while they still have stops to do)
			bool bBack = !(Fleet.IsValidIndex(Driven) && DriverStop >= 0);
			for (int32 Vi = 0; Vi < Fleet.Num(); ++Vi)
			{
				bBack = bBack && (Vi == Driven || Fleet[Vi].Lag <= 1e-3f);
			}
			if (bBack)
			{
				bPlaying = false;
				bDone = true;
			}
		}
	}
	static TWeakObjectPtr<AElectroTraffic> Traffic;
	static TWeakObjectPtr<AElectroCrowd> Crowd;
	if (!Traffic.IsValid())
	{
		TActorIterator<AElectroTraffic> It(GetWorld());
		Traffic = It ? *It : nullptr;
	}
	if (!Crowd.IsValid())
	{
		TActorIterator<AElectroCrowd> It(GetWorld());
		Crowd = It ? *It : nullptr;
	}
	FCollisionQueryParams WallQ(TEXT("ElectroVanRoom"), false, this);
	for (const TWeakObjectPtr<AActor> A : {TWeakObjectPtr<AActor>(Traffic.Get()), TWeakObjectPtr<AActor>(Crowd.Get())})
	{
		if (A.IsValid())
		{
			WallQ.AddIgnoredActor(A.Get());
		}
	}
	const APawn* Player = PC ? PC->GetPawn() : nullptr;
	const FVector Me = Player ? Player->GetActorLocation() - FVector(0, 0, 165.f) : FVector(1e9);
	if (bClock)  // the sun follows the plan: minute 0 is 09:00 (the first van leaves at 08:30, in daylight)
	{
		for (TActorIterator<AElectroDayNight> It(GetWorld()); It; ++It)
		{
			It->SetHour(9.f + Min / 60.f);
		}
	}
	for (int32 Vi = 0; Vi < Fleet.Num(); ++Vi)
	{
		FVehicle& V = Fleet[Vi];
		const TArray<FSample>& S = V.Samples;
		if (S.Num() == 0 || !V.Comp || Vi == Driven)
		{
			continue;
		}
		const float Tv = Min - V.Lag;  // the van's own time: behind the timetable by what it waited
		int32 Lo = 0, Hi = S.Num() - 1;
		if (Tv <= S[0].T)
		{
			Hi = 0;
		}
		else if (Tv >= S.Last().T)
		{
			Lo = Hi;
		}
		else
		{
			while (Hi - Lo > 1)
			{
				const int32 Mid = (Lo + Hi) / 2;
				(S[Mid].T <= Tv ? Lo : Hi) = Mid;
			}
		}
		const FSample& A = S[Lo];
		const FSample& B = S[Hi];
		const float F = Hi > Lo ? FMath::Clamp((Tv - A.T) / FMath::Max(B.T - A.T, 1e-6f), 0.f, 1.f) : 0.f;
		V.Pos = FMath::Lerp(A.P, B.P, F);
		{
			// (U67: the heading turned from one sample's to the next along the way, and eased: it had snapped round every
			// 8 m on a curve, the van shaking as it went, "araçlar yoldayken titrememeli")
			const bool bMove = B.T > A.T && FVector::Dist2D(A.P, B.P) > 1.f;
			const float Raw = bMove ? A.Yaw + FMath::FindDeltaAngleDegrees(A.Yaw, B.Yaw) * F : (Lo > 0 ? A.Yaw : B.Yaw);
			const float Step = FMath::FindDeltaAngleDegrees(V.Yaw, Raw);
			V.Yaw = V.bYawSet && FMath::Abs(Step) < 60.f ? V.Yaw + Step * (1.f - FMath::Exp(-DeltaSeconds * 8.f)) : Raw;
			V.bYawSet = true;
		}
		V.bUnder = A.bUnder && B.bUnder;
		if (!bYard && (Tv <= S[0].T || Tv >= S.Last().T))  // at the depot (no yard found), before the day and after it: one behind the other, 9 m apart
		{
			V.Pos -= FRotator(0.f, V.Yaw, 0.f).Vector() * (900.f * Vi);
			V.Pos.Z = Ground(FVector2D(V.Pos), V.Pos.Z);
		}
		const FVector Fwd = FRotator(0.f, V.Yaw, 0.f).Vector();
		const FVector Right = FRotator(0.f, V.Yaw + 90.f, 0.f).Vector();
		// the right-hand lane, 1.6 m off the line; but 1.35 m from a wall, a bollard or a parked car either side (its rear,
		// middle and front traced at 1.2 and 0.6 m up), in the middle where the street is narrower than that
		float Want = 160.f;
		V.bMoving = Hi > Lo && FVector::Dist2D(A.P, B.P) > 1.f;
		if (A.bYard || B.bYard || (Lo == Hi && S[Lo].bYard))
		{
			Want = 0.f;
		}
		else if (!V.bUnder)
		{
			float R = 450.f, L = 450.f;
			FHitResult Hit;
			for (int32 k = 0; k < 6; ++k)  // (at 0.6 m too: the bollards, the parked cars' bumpers)
			{
				const FVector O = V.Pos + Fwd * (k % 3 - 1) * 250.f + FVector(0, 0, k < 3 ? 120.f : 60.f);
				if (GetWorld()->LineTraceSingleByChannel(Hit, O, O + Right * 450.f, ECC_Visibility, WallQ))
				{
					R = FMath::Min(R, Hit.Distance);
				}
				if (GetWorld()->LineTraceSingleByChannel(Hit, O, O - Right * 450.f, ECC_Visibility, WallQ))
				{
					L = FMath::Min(L, Hit.Distance);
				}
			}
			const float Most = R - 135.f, Least = 135.f - L;
			Want = Most >= Least ? FMath::Clamp(160.f, Least, Most) : (Most + Least) * .5f;
		}
		V.Off = V.bSeen ? FMath::FInterpTo(V.Off, Want, DeltaSeconds, 3.f) : Want;
		const FVector At = V.Pos + Right * V.Off;
		// someone in front while it drives (a car, a person, the player or the player's van, 5 m ahead of its nose, 2.2 m
		// wide): it waits, the timetable going on without it; clear, it makes the time up at half as fast again
		if (bPlaying && Hi > Lo && FVector::Dist2D(A.P, B.P) > 1.f)
		{
			const FVector Nose = At + Fwd * 330.f;
			auto Ahead = [&](const FVector& P, float Half)
			{
				const FVector G = P - Nose;
				const float D = FVector::DotProduct(G, Fwd);
				return D > -100.f && D < 500.f && FMath::Abs(FVector::DotProduct(G, Right)) < Half && FMath::Abs(G.Z) < 300.f;
			};
			bool bBlocked = Ahead(Me, 140.f) || (Traffic.IsValid() && Traffic->Blocking(Nose, Fwd, 500.f, 110.f)) || (Crowd.IsValid() && Crowd->Blocking(Nose, Fwd, 400.f, 130.f));
			if (Fleet.IsValidIndex(Driven) && Fleet[Driven].Comp)
			{
				const FVector P = Fleet[Driven].Comp->GetComponentLocation();
				bBlocked = bBlocked || Ahead(P - Fwd * 320.f, 220.f) || Ahead(P, 220.f);
			}
			// another van on its way in front (out of the yard one after another, the same street): it waits behind it;
			// two over each other (the same way out at the same minute), the one later in the list waits (never one
			// already ahead for one behind it: nobody waits for the other both ways). Through one standing at a stop
			// it goes as before (the stop's kerb)
			for (int32 Oi = 0; Oi < Fleet.Num() && !bBlocked && !V.bUnder; ++Oi)
			{
				const FVehicle& O = Fleet[Oi];
				if (Oi != Vi && Oi != Driven && O.Comp && O.bMoving && !O.bUnder)
				{
					const FVector P = O.Comp->GetComponentLocation();
					bBlocked = Ahead(P - Fwd * 320.f, 220.f) || Ahead(P, 220.f)
						|| (Oi < Vi && FVector::Dist2D(P, At) < 450.f && FVector::DotProduct(P - At, Fwd) > -100.f
							&& FVector::DotProduct(O.Comp->GetForwardVector(), Fwd) > .5f);
				}
			}
			// (U67: held 0.6 s after what was in front has gone, and its time eased down to a stop and up again: it had
			// stopped and gone from frame to frame while someone walked at the edge of its box)
			V.HoldFor = bBlocked ? .6f : FMath::Max(V.HoldFor - DeltaSeconds, 0.f);
			const float FlowWant = V.HoldFor > 0.f ? 0.f : 1.f + .5f * FMath::Clamp(V.Lag / .05f, 0.f, 1.f);
			V.Flow += FMath::Clamp(FlowWant - V.Flow, -1.6f * DeltaSeconds, 1.f * DeltaSeconds);
			V.Lag = FMath::Clamp(V.Lag + DeltaSeconds * Rate * (1.f - V.Flow), 0.f, 30.f);
		}
		else if (bPlaying && Min >= End)
		{
			V.Lag = FMath::Max(0.f, V.Lag - DeltaSeconds * Rate * .5f);
		}
		// on the ground where it is (1.6 m off the route's line, where the line's height is not the ground's: the camber,
		// a kerb's slope), its axles each on it, tilted with the slope; lifted by what the ground under its middle stands
		// over them (a crest). Level as before where nothing is under it (a tunnel)
		FVector Place = At;
		float Pitch = 0.f;
		if (!V.bUnder)
		{
			static FCollisionQueryParams GroundQ = [this]
			{
				FCollisionQueryParams Q(TEXT("ElectroFleetGround"), true, this);
				for (TActorIterator<AElectroInstances> It(GetWorld()); It; ++It)
				{
					Q.AddIgnoredActor(*It);
				}
				for (TActorIterator<AElectroTraffic> It(GetWorld()); It; ++It)
				{
					Q.AddIgnoredActor(*It);
				}
				for (TActorIterator<AElectroCrowd> It(GetWorld()); It; ++It)
				{
					Q.AddIgnoredActor(*It);
				}
				return Q;
			}();
			FHitResult Hit;
			float Zr = At.Z, Zf = At.Z, Zm = At.Z;
			const bool bR = GetWorld()->LineTraceSingleByChannel(Hit, At - Fwd * 230.f + FVector(0, 0, 200.f), At - Fwd * 230.f - FVector(0, 0, 300.f), ECC_Visibility, GroundQ);
			Zr = bR ? Hit.ImpactPoint.Z : Zr;
			const bool bF = GetWorld()->LineTraceSingleByChannel(Hit, At + Fwd * 230.f + FVector(0, 0, 200.f), At + Fwd * 230.f - FVector(0, 0, 300.f), ECC_Visibility, GroundQ);
			Zf = bF ? Hit.ImpactPoint.Z : Zf;
			if (bR && bF)
			{
				Zm = GetWorld()->LineTraceSingleByChannel(Hit, At + FVector(0, 0, 200.f), At - FVector(0, 0, 300.f), ECC_Visibility, GroundQ) ? Hit.ImpactPoint.Z : Zm;
				Place.Z = FMath::Max((Zr + Zf) * .5f, Zm);
				Pitch = FMath::RadiansToDegrees(FMath::Atan2(Zf - Zr, 460.f));
			}
		}
		V.Comp->SetWorldLocationAndRotation(Place, FRotator(Pitch, V.Yaw, 0.f));
		V.Comp->SetVisibility(!V.bUnder, true);
	}
	Animate(DeltaSeconds);
	UpdateMarkers(DeltaSeconds);
	UpdateDriver(FMath::Min(DeltaSeconds, .1f));
	UpdateGuide();
}

void AElectroFleet::Animate(float DeltaSeconds)
{
	// for every van, the timetable's and the driven one alike, from how it moved since the last frame: the wheels roll
	// (the distance over their radius), the front ones steer (the driven van's wheel; the others from the turn rate and
	// a 4.3 m wheelbase), the brake light shows while it slows, the headlamps are on at night
	static TWeakObjectPtr<AElectroDayNight> Day;
	if (!Day.IsValid())
	{
		TActorIterator<AElectroDayNight> It(GetWorld());
		Day = It ? *It : nullptr;
	}
	const float Night = Day.IsValid() ? Day->NightNow() : 0.f;
	const float Dt = FMath::Max(DeltaSeconds, 1e-4f);
	for (int32 Vi = 0; Vi < Fleet.Num(); ++Vi)
	{
		FVehicle& V = Fleet[Vi];
		if (!V.Comp)
		{
			continue;
		}
		const FVector P = V.Comp->GetComponentLocation();
		const float Yaw = V.Comp->GetComponentRotation().Yaw;
		float Ds = V.bSeen ? FVector::DotProduct(P - V.Last, FRotator(0.f, Yaw, 0.f).Vector()) : 0.f;
		if (FMath::Abs(Ds) > 5000.f)  // a jump (the day again, let go by the driver): no wheel turns for it
		{
			Ds = 0.f;
		}
		const float Before = V.Speed;
		V.Speed = FMath::FInterpTo(V.Speed, Ds / Dt, Dt, 8.f);
		const float Acc = (V.Speed - Before) / Dt;
		V.Spin = FMath::Fmod(V.Spin + FMath::RadiansToDegrees(Ds / V.Radius), 360.f);
		float Want = DrivenSteer;
		if (Vi != Driven)
		{
			const float Turn = FMath::DegreesToRadians(FMath::FindDeltaAngleDegrees(V.LastYaw, Yaw)) / Dt;
			Want = FMath::Abs(V.Speed) > 50.f ? FMath::RadiansToDegrees(FMath::Atan(430.f * Turn / V.Speed)) : 0.f;
		}
		V.Steer = FMath::FInterpTo(V.Steer, FMath::Clamp(Want, -35.f, 35.f), Dt, 8.f);
		for (int32 w = 0; w < V.Hubs.Num(); ++w)
		{
			V.Hubs[w]->SetRelativeRotation(FRotator(-V.Spin, w < 2 ? V.Steer : 0.f, 0.f));  // rolls forward, then steers
		}
		V.Brake = FMath::FInterpTo(V.Brake, Acc < -150.f && V.Speed > 20.f ? 1.f : 0.f, Dt, 10.f);
		if (V.Tail)
		{
			V.Tail->SetScalarParameterValue(TEXT("Brake"), V.Brake);
		}
		for (USpotLightComponent* L : V.Heads)
		{
			L->SetVisibility(Night > .3f && V.Comp->IsVisible());
		}
		V.Last = P;
		V.LastYaw = Yaw;
		V.bSeen = true;
	}
}

AElectroFleet::FState AElectroFleet::StateOf(int32 Vi, float M) const
{
	// cityplay.js's state(): at plan minute M, the vehicle's status, battery (kWh), load (kg), next stop
	FState R;
	const TArray<FStop>& S = Fleet[Vi].Stops;
	if (S.Num() < 2)
	{
		return R;
	}
	if (M <= S[0].Dep)
	{
		return {TEXT("depoda"), S[0].Soc, S[0].Load, &S[1], nullptr};
	}
	if (M >= S.Last().Arr)
	{
		return {TEXT("döndü"), S.Last().Soc, 0.f, nullptr, nullptr};
	}
	for (int32 k = 1; k < S.Num(); ++k)
	{
		const FStop& P = S[k - 1];
		const FStop& St = S[k];
		const FNode* N = NodeById.Find(St.Node);
		if (M < St.Arr)
		{
			const float F = (M - P.Dep) / FMath::Max(St.Arr - P.Dep, 1e-6f);
			return {TEXT("yolda"), P.SocDep + (St.Soc - P.SocDep) * F, P.Load, &St, nullptr};
		}
		if (M < St.Dep)
		{
			const FStop* Next = S.IsValidIndex(k + 1) ? &S[k + 1] : nullptr;
			if (N && N->Kind == 's')
			{
				const float F = FMath::Max(0.f, (M - St.Start) / FMath::Max(St.Dep - St.Start, 1e-6f));
				return {M < St.Start ? TEXT("bekliyor") : TEXT("şarjda"), St.Soc + (St.SocDep - St.Soc) * F, St.Load, Next, &St};
			}
			return {M < St.Start ? TEXT("bekliyor") : TEXT("teslimatta"), St.Soc, N && N->Kind == 'c' && M < St.Start ? P.Load : St.Load, Next, &St};
		}
	}
	return R;
}

int32 AElectroFleet::Served(float M) const
{
	int32 N = 0;
	for (const TPair<FString, TArray<FVector4f>>& S : ServiceOf)
	{
		N += CustomerState(S.Key, M) == 'd';
	}
	return N;
}

void AElectroFleet::StartRound(int32 Vi)
{
	// taken at the wheel: its round goes on from the stop its timetable had it going to; the customers left on it are
	// the player's to hand over (the timetable no longer does them); let go, the timetable again
	DriverOwed.Reset();
	DriverStop = -1;
	HandOverT = -1.f;
	if (!Fleet.IsValidIndex(Vi))
	{
		return;
	}
	const TArray<FStop>& S = Fleet[Vi].Stops;
	const FStop* Next = StateOf(Vi, Min - Fleet[Vi].Lag).Next;
	if (!Next)
	{
		return;
	}
	DriverStop = int32(Next - S.GetData());
	while (S.IsValidIndex(DriverStop) && DriverDone.Contains(S[DriverStop].Node))
	{
		++DriverStop;
	}
	for (int32 k = DriverStop; k < S.Num(); ++k)
	{
		const FNode* N = NodeById.Find(S[k].Node);
		if (N && N->Kind == 'c' && !DriverDone.Contains(S[k].Node))
		{
			DriverOwed.Add(S[k].Node);
		}
	}
}

const AElectroFleet::FNode* AElectroFleet::DriverGoal() const
{
	return Fleet.IsValidIndex(Driven) && Fleet[Driven].Stops.IsValidIndex(DriverStop) ? NodeById.Find(Fleet[Driven].Stops[DriverStop].Node) : nullptr;
}

void AElectroFleet::UpdateDriver(float Dt)
{
	const FNode* N = DriverGoal();
	if (!N || !Fleet[Driven].Comp)
	{
		HandOverT = -1.f;
		return;
	}
	FVehicle& V = Fleet[Driven];
	const FVector Van = V.Comp->GetComponentLocation();
	auto Kerb = [](const FNode* Nd) { return Nd->Kerb.Z != 0.f ? Nd->Kerb : Nd->Pos; };
	const bool bStill = FMath::Abs(V.Speed) < 15.f;  // (still: under 0.5 km/h)
	bool bHere = FVector::Dist2D(Van, Kerb(N)) < 1500.f;
	int32 At = DriverStop;
	// stood at another of this van's customers, one further on its list (U60): handed over there, out of turn
	for (int32 k = DriverStop + 1; !bHere && bStill && k < V.Stops.Num(); ++k)
	{
		const FNode* O = NodeById.Find(V.Stops[k].Node);
		if (O && O->Kind == 'c' && !DriverDone.Contains(O->Id) && FVector::Dist2D(Van, Kerb(O)) < 1500.f)
		{
			N = O;
			At = k;
			bHere = true;
		}
	}
	const FStop& St = V.Stops[At];
	AElectroHUD* Hud = nullptr;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		Hud = Cast<AElectroHUD>(PC->GetHUD());
	}
	auto Next = [&]()
	{
		++DriverStop;
		while (V.Stops.IsValidIndex(DriverStop) && DriverDone.Contains(V.Stops[DriverStop].Node))
		{
			++DriverStop;
		}
		HandOverT = -1.f;
	};
	if (N->Kind == 'c')
	{
		if (!(bHere && bStill))
		{
			HandOverT = -1.f;
			return;
		}
		HandOverT = FMath::Max(HandOverT, 0.f) + Dt / 5.f;
		if (HandOverT >= 1.f)
		{
			DriverDone.Add(St.Node);
			DriverOwed.Remove(St.Node);
			UE_LOG(LogElectro, Display, TEXT("Driver: handed over customer %s (%d by the player, %d in all)"), *St.Node, DriverDone.Num(), Served(Min));
			if (Hud)
			{
				Hud->Delivered(FString::Printf(TEXT("TESLİM EDİLDİ  ·  Müşteri %s"), *St.Node),
					FString::Printf(TEXT("Senin teslimatın: %d   ·   gün toplamı %d / %d"), DriverDone.Num(), Served(Min), Customers));
			}
			if (At == DriverStop)
			{
				Next();
			}
			else
			{
				HandOverT = -1.f;
			}
		}
		return;
	}
	HandOverT = -1.f;
	if (N->Kind == 's')
	{
		// the plan's charging stop: done once charged here to the plan's level on leaving it (or near full); passed by
		// (stood at the stop after it): left out
		// (not needed, the battery already at the plan's level there: passed at once, no stop to make)
		const FNode* After = V.Stops.IsValidIndex(DriverStop + 1) ? NodeById.Find(V.Stops[DriverStop + 1].Node) : nullptr;
		const bool bEnough = DrivenSoc >= FMath::Min(St.SocDep, BatteryKwh * .97f) - .05f;
		if (bEnough && !bHere)
		{
			UE_LOG(LogElectro, Display, TEXT("Driver: charge enough, %s left out"), *St.Node);
			Next();
		}
		else if (bHere && bStill && bEnough)
		{
			UE_LOG(LogElectro, Display, TEXT("Driver: charged at %s"), *St.Node);
			if (Hud)
			{
				Hud->Delivered(TEXT("ŞARJ TAMAM"), TEXT("Sıradaki durağa: oklar gösteriyor"));
			}
			Next();
		}
		else if (After && bStill && FVector::Dist2D(Van, Kerb(After)) < 1500.f)
		{
			UE_LOG(LogElectro, Display, TEXT("Driver: passed the charging stop %s"), *St.Node);
			Next();
		}
		return;
	}
	if (bHere && bStill)  // the depot: the round done
	{
		if (Hud)
		{
			Hud->Delivered(TEXT("DEPOYA DÖNDÜN"), FString::Printf(TEXT("Bugün senin teslimatın: %d"), DriverDone.Num()));
		}
		DriverStop = -1;
	}
}



TCHAR AElectroFleet::CustomerState(const FString& Id, float M) const
{
	// the player's own: handed over, being handed over, still to do (not by the timetable while they drive its van)
	if (DriverDone.Contains(Id))
	{
		return 'd';
	}
	if (DriverOwed.Contains(Id))
	{
		const FNode* Goal = DriverGoal();
		return HandOverT >= 0.f && Goal && Goal->Id == Id ? 's' : 'w';
	}
	if (const TArray<FVector4f>* S = ServiceOf.Find(Id))
	{
		for (const FVector4f& V : *S)
		{
			if (M >= V.W)
			{
				return 'd';
			}
			if (M >= V.Z)
			{
				return 's';
			}
		}
	}
	return 'w';
}

bool AElectroFleet::IsCharging(const FString& Id, float M) const
{
	if (const TArray<FVector4f>* S = ChargeOf.Find(Id))
	{
		for (const FVector4f& V : *S)
		{
			if (M >= V.Z && M < V.W)
			{
				return true;
			}
		}
	}
	return false;
}

void AElectroFleet::Faster()
{
	static const float Rates[] = {1.f / 60.f, 2.f / 60.f, 5.f / 60.f, 10.f / 60.f, .5f, 1.f, 2.f, 10.f, 60.f};  // real time x1 ... x3600
	for (float R : Rates)
	{
		if (R > Rate * 1.01f)
		{
			Rate = R;
			return;
		}
	}
}

void AElectroFleet::Slower()
{
	static const float Rates[] = {60.f, 10.f, 2.f, 1.f, .5f, 10.f / 60.f, 5.f / 60.f, 2.f / 60.f, 1.f / 60.f};
	for (float R : Rates)
	{
		if (R < Rate * .99f)
		{
			Rate = R;
			return;
		}
	}
}

FString AElectroFleet::Clock(float M) const
{
	const int32 T = FMath::RoundToInt(540.f + M);  // plan minute 0 is 09:00
	return FString::Printf(TEXT("%02d:%02d"), FMath::FloorToInt(T / 60.f), ((T % 60) + 60) % 60);
}

void AElectroFleet::PlaceChargers()
{
	// one place for the stations at the same point (Open Charge Map lists a place's chargers apart): its road and heading
	// from the route that comes there, else from the nearest lane within 150 m; the units 6 m apart along it on the
	// right-hand pavement (4.2 m off the lane's line, short of a wall), facing the road, a green bay before each
	if (!ChargerMesh)
	{
		return;
	}
	UInstancedStaticMeshComponent* Units = NewObject<UInstancedStaticMeshComponent>(this);
	Units->SetStaticMesh(ChargerMesh);
	Units->SetupAttachment(RootComponent);
	Units->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Units->RegisterComponent();
	UInstancedStaticMeshComponent* Bays = NewObject<UInstancedStaticMeshComponent>(this);
	Bays->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")));
	if (BayMaterial)
	{
		Bays->SetMaterial(0, BayMaterial);
	}
	Bays->SetupAttachment(RootComponent);
	Bays->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Bays->SetCastShadow(false);
	Bays->bAffectDistanceFieldLighting = false;
	Bays->RegisterComponent();
	TMap<FIntPoint, TArray<const FNode*>> Places;
	for (const TPair<FString, FNode>& N : NodeById)
	{
		if (N.Value.Kind == 's')
		{
			Places.FindOrAdd(FIntPoint(FMath::RoundToInt(N.Value.Pos.X / 300.f), FMath::RoundToInt(N.Value.Pos.Y / 300.f))).Add(&N.Value);
		}
	}
	FCollisionQueryParams Q(TEXT("ElectroChargers"), true, this);
	for (TActorIterator<AElectroInstances> It(GetWorld()); It; ++It)
	{
		Q.AddIgnoredActor(*It);
	}
	int32 Placed = 0;
	for (const TPair<FIntPoint, TArray<const FNode*>>& Pl : Places)
	{
		const FNode* Lead = Pl.Value[0];
		for (const FNode* N : Pl.Value)
		{
			if (N->bOnRoute)
			{
				Lead = N;
			}
		}
		FVector Road = Lead->bOnRoute ? Lead->Kerb : Lead->Pos;
		float Yaw = Lead->KerbYaw;
		bool bRoad = Lead->bOnRoute;
		if (!bRoad)  // the nearest lane
		{
			const FIntPoint C(FMath::FloorToInt(Road.X / 5000.f), FMath::FloorToInt(Road.Y / 5000.f));
			float Best = 15000.f * 15000.f;
			for (int32 dx = -3; dx <= 3; ++dx)
			{
				for (int32 dy = -3; dy <= 3; ++dy)
				{
					if (const TArray<FVector4f>* L = LaneAt.Find(C + FIntPoint(dx, dy)))
					{
						for (const FVector4f& V : *L)
						{
							const float D = FVector2D::DistSquared(FVector2D(V.X, V.Y), FVector2D(Road));
							if (D < Best)
							{
								Best = D;
								Road = FVector(V.X, V.Y, V.Z);
								Yaw = V.W;
								bRoad = true;
							}
						}
					}
				}
			}
		}
		const FVector Fwd = FRotator(0.f, Yaw, 0.f).Vector(), Right = FRotator(0.f, Yaw + 90.f, 0.f).Vector();
		for (int32 u = 0; u < Pl.Value.Num(); ++u)
		{
			const FVector Along = Road + Fwd * (600.f * (u - (Pl.Value.Num() - 1) * .5f));
			float Off = bRoad ? 420.f : 0.f;
			FHitResult Hit;
			if (bRoad && GetWorld()->LineTraceSingleByChannel(Hit, Along + Right * 150.f + FVector(0, 0, 100.f), Along + Right * 520.f + FVector(0, 0, 100.f), ECC_Visibility, Q))
			{
				Off = FMath::Max(150.f + Hit.Distance - 90.f, 260.f);  // short of the wall
			}
			FVector At = Along + Right * Off;
			At.Z = Ground(FVector2D(At), Along.Z);
			Units->AddInstance(FTransform(FRotator(0.f, Yaw - 90.f, 0.f), At), true);
			ChargerAt.Add(At);
			UE_LOG(LogElectro, Verbose, TEXT("Charger %s at %s yaw %.0f%s"), *Lead->Name, *At.ToString(), Yaw - 90.f, bRoad ? TEXT("") : TEXT(" (no road)"));
			if (bRoad)
			{
				FVector B = Along + Right * 170.f;
				B.Z = Ground(FVector2D(B), Along.Z) + 1.f;
				Bays->AddInstance(FTransform(FRotator(0.f, Yaw, 0.f), B, FVector(5.5f, 2.2f, .02f)), true);
			}
			++Placed;
		}
	}
	UE_LOG(LogElectro, Display, TEXT("Fleet: %d chargers at %d places"), Placed, Places.Num());
}

void AElectroFleet::ShowCab(UStaticMeshComponent* C, bool bShow) const
{
	// (U73: held in the root set: a raw static pointer, it was gathered as garbage while no cab showed it, and the next
	// switch to the seat wrote through it, a crash in SetMaterial at 0x400)
	static UMaterialInterface* Hidden = [] { UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Fleet/M_Hidden.M_Hidden")); if (M) { M->AddToRoot(); } return M; }();
	if (!C || !Hidden || !bOwnCab)
	{
		return;
	}
	const TArray<FName> Slots = C->GetMaterialSlotNames();
	for (int32 i = 0; i < Slots.Num(); ++i)
	{
		if (Slots[i].ToString().StartsWith(TEXT("cab_")))
		{
			C->SetMaterial(i, bShow ? nullptr : Hidden);  // (none: the mesh's own)
		}
	}
}
