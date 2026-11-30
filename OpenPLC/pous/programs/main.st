PROGRAM main
  VAR
    Sensor_1_Temperature_x10 : INT AT %MW0 := 700;
    Sensor_2_Temperature_x10 : INT AT %MW1 := 700;
    Sensor_3_Temperature_x10 : INT AT %MW2 := 700;
    Coolant_Flow_x10 : INT AT %MW3 := 0;
    Coolant_Inlet_Temperature_x10 : INT AT %MW4 := 250;
    Voted_Temperature_x10 : INT AT %MW5 := 700;
    Pump_Speed_Percent : INT AT %MW6 := 0;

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

    Cooling_ON : BOOL AT %QX0.0 := FALSE;
    High_Temp_Alarm : BOOL AT %QX0.1 := FALSE;
    Cooling_Valve_Open : BOOL AT %QX0.2 := FALSE;
    Low_Flow_Alarm : BOOL AT %QX0.3 := FALSE;
    Sensor_Vote_Valid : BOOL AT %QX0.4 := FALSE;
    Sensor_1_Rejected : BOOL AT %QX0.5 := FALSE;
    Sensor_2_Rejected : BOOL AT %QX0.6 := FALSE;
    Sensor_3_Rejected : BOOL AT %QX0.7 := FALSE;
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

END_PROGRAM
