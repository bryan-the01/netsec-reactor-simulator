PROGRAM main
  VAR
    Sensor_1_Temperature_x10 AT %MW0 : INT := 700;
    Sensor_2_Temperature_x10 AT %MW1 : INT := 700;
    Sensor_3_Temperature_x10 AT %MW2 : INT := 700;
    Coolant_Flow_x10 AT %MW3 : INT := 0;
    Coolant_Inlet_Temperature_x10 AT %MW4 : INT := 250;
    Voted_Temperature_x10 AT %MW5 : INT := 700;
    Pump_Speed_Percent AT %MW6 : INT := 0;
  END_VAR

  VAR
    Sensor_1_Temperature : REAL := 70.0;
    Sensor_2_Temperature : REAL := 70.0;
    Sensor_3_Temperature : REAL := 70.0;
    Coolant_Flow : REAL := 0.0;
    Voted_Temperature : REAL := 70.0;
    Sensor_Tolerance_C : REAL := 5.0;
    Design_Flow_L_Min : REAL := 12.0;
    Sensor_1_2_Agree : BOOL := FALSE;
    Sensor_1_3_Agree : BOOL := FALSE;
    Sensor_2_3_Agree : BOOL := FALSE;
    Flow_Delay : TON;
  END_VAR

  VAR
    Cooling_ON AT %QX0.0 : BOOL := FALSE;
    High_Temp_Alarm AT %QX0.1 : BOOL := FALSE;
    Cooling_Valve_Open AT %QX0.2 : BOOL := FALSE;
    Low_Flow_Alarm AT %QX0.3 : BOOL := FALSE;
    Sensor_Vote_Valid AT %QX0.4 : BOOL := FALSE;
    Sensor_1_Rejected AT %QX0.5 : BOOL := FALSE;
    Sensor_2_Rejected AT %QX0.6 : BOOL := FALSE;
    Sensor_3_Rejected AT %QX0.7 : BOOL := FALSE;
    GRFICS_Run_Bit AT %QX5.0 : BOOL := TRUE;
  END_VAR

  VAR
    GRFICS_Feed2_Valve AT %QW102 : UINT := 0;
    GRFICS_Feed2_Flow AT %QW103 : UINT := 0;
    GRFICS_Purge_Valve AT %QW104 : UINT := 0;
    GRFICS_Purge_Flow AT %QW105 : UINT := 0;
    GRFICS_Pressure_Display AT %QW108 : UINT := 0;
    GRFICS_Level_Display AT %QW109 : UINT := 0;
  END_VAR

(* Convert the temperature and flow measurements from tenths to engineering units. *)
Sensor_1_Temperature := INT_TO_REAL(Sensor_1_Temperature_x10) / 10.0;
Sensor_2_Temperature := INT_TO_REAL(Sensor_2_Temperature_x10) / 10.0;
Sensor_3_Temperature := INT_TO_REAL(Sensor_3_Temperature_x10) / 10.0;
Coolant_Flow := INT_TO_REAL(Coolant_Flow_x10) / 10.0;

(* Accept a reading only when at least two sensors agree within 5 C. *)
Sensor_Vote_Valid := FALSE;
Sensor_1_Rejected := FALSE;
Sensor_2_Rejected := FALSE;
Sensor_3_Rejected := FALSE;
Sensor_1_2_Agree := ABS(Sensor_1_Temperature - Sensor_2_Temperature)
                    <= Sensor_Tolerance_C;
Sensor_1_3_Agree := ABS(Sensor_1_Temperature - Sensor_3_Temperature)
                    <= Sensor_Tolerance_C;
Sensor_2_3_Agree := ABS(Sensor_2_Temperature - Sensor_3_Temperature)
                    <= Sensor_Tolerance_C;

IF Sensor_1_2_Agree AND Sensor_1_3_Agree AND Sensor_2_3_Agree THEN
    Voted_Temperature := (Sensor_1_Temperature + Sensor_2_Temperature
                          + Sensor_3_Temperature) / 3.0;
    Sensor_Vote_Valid := TRUE;
ELSIF Sensor_1_2_Agree AND NOT Sensor_1_3_Agree AND NOT Sensor_2_3_Agree THEN
    Voted_Temperature := (Sensor_1_Temperature + Sensor_2_Temperature) / 2.0;
    Sensor_3_Rejected := TRUE;
    Sensor_Vote_Valid := TRUE;
ELSIF Sensor_1_3_Agree AND NOT Sensor_1_2_Agree AND NOT Sensor_2_3_Agree THEN
    Voted_Temperature := (Sensor_1_Temperature + Sensor_3_Temperature) / 2.0;
    Sensor_2_Rejected := TRUE;
    Sensor_Vote_Valid := TRUE;
ELSIF Sensor_2_3_Agree AND NOT Sensor_1_2_Agree AND NOT Sensor_1_3_Agree THEN
    Voted_Temperature := (Sensor_2_Temperature + Sensor_3_Temperature) / 2.0;
    Sensor_1_Rejected := TRUE;
    Sensor_Vote_Valid := TRUE;
ELSE
    (* No majority: reject all readings and command maximum cooling. *)
    Voted_Temperature := 0.0;
    Sensor_1_Rejected := TRUE;
    Sensor_2_Rejected := TRUE;
    Sensor_3_Rejected := TRUE;
END_IF;

IF Sensor_Vote_Valid THEN
    Voted_Temperature_x10 := REAL_TO_INT(Voted_Temperature * 10.0);

    (* Educational controller curve: 0% at 60 C and 100% at 85 C. *)
    IF Voted_Temperature <= 60.0 THEN
        Pump_Speed_Percent := 0;
    ELSIF Voted_Temperature >= 85.0 THEN
        Pump_Speed_Percent := 100;
    ELSE
        Pump_Speed_Percent := REAL_TO_INT((Voted_Temperature - 60.0) * 4.0);
    END_IF;

    High_Temp_Alarm := Voted_Temperature >= 90.0;
ELSE
    Voted_Temperature_x10 := 0;
    Pump_Speed_Percent := 100;
    High_Temp_Alarm := FALSE;
END_IF;

Cooling_ON := Pump_Speed_Percent > 0;
Cooling_Valve_Open := Cooling_ON;

(* Alarm if actual flow remains below half the requested flow for 3 seconds. *)
Flow_Delay(
    IN := Cooling_ON AND
          (Coolant_Flow < Design_Flow_L_Min
           * INT_TO_REAL(Pump_Speed_Percent) / 200.0),
    PT := T#3s
);
Low_Flow_Alarm := Flow_Delay.Q;

(* Mirror reactor state into the stock GRFICS/Scada-LTS display map. *)
GRFICS_Feed2_Valve := REAL_TO_UINT(
    LIMIT(0.0, Coolant_Flow / Design_Flow_L_Min, 1.0) * 65535.0
);
GRFICS_Feed2_Flow := GRFICS_Feed2_Valve;

IF Sensor_Vote_Valid THEN
    GRFICS_Purge_Valve := REAL_TO_UINT(
        LIMIT(0.0, (Voted_Temperature - 50.0) / 60.0, 1.0) * 65535.0
    );
ELSE
    GRFICS_Purge_Valve := 65535;
END_IF;

GRFICS_Purge_Flow := GRFICS_Purge_Valve;
GRFICS_Pressure_Display := GRFICS_Purge_Valve;
GRFICS_Level_Display := GRFICS_Feed2_Valve;
GRFICS_Run_Bit := TRUE;

END_PROGRAM

CONFIGURATION Config0
  RESOURCE Res0 ON PLC
    TASK task0(INTERVAL := T#20ms, PRIORITY := 0);
    PROGRAM instance0 WITH task0 : main;
  END_RESOURCE
END_CONFIGURATION
