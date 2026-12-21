# Patient Kiosk Module

This directory contains the patient-facing part of MedGate.

## Entry Point

```bash
cd Clinic
python3 kiosk_main.py
```

`kiosk_main.py` creates a stacked patient interface with the following screens:

1. Patient kiosk menu
2. Existing-patient check-in
3. Find Patient / Print Card (read-only)

Patient access is read-only. Patients cannot be created, edited, or deleted from the kiosk; records are managed directly in Airtable.

The same router is embedded inside the complete application through `medication_sys/medicine_menu.py`.

## Files

### `kiosk_main.py`

Routes between the patient kiosk screens.

### `checkingui.py`

Handles returning-patient check-in.

- Accepts Personal ID or full name.
- Uses exact matching rather than partial-name matching.
- Displays the patient's stored profile after a successful search.
- Supports scanner input because the barcode scanner behaves like a keyboard.

### `patient_lookup_screen.py`

Finds an existing patient and prints their card. Read-only.

- **Scan a card:** the scanned value (raw Personal ID) must match exactly one record's `Personal ID`. If no record or more than one record matches, an error is shown and nothing is opened.
- **Search by name:** partial, case-insensitive match on `Name` (an exact `Personal ID` typed into the box is also matched). Results are listed with name, ID, and date of birth so staff can choose the correct patient. At most 50 results are shown.
- **Profile:** read-only view of the patient's fields with a `Print / Reprint Card` button.
- No match shows an error; there is no option to add a patient.

### `kiosk_theme.py`

Makes the application-wide theme (`../app_theme.py`) importable when the kiosk runs on its own. The whole system - patient kiosk, medication screens, and dialogs - shares one font family (first installed of Noto Sans, DejaVu Sans, Segoe UI, Arial), one size/weight scale sized for a 1366x768 HDMI monitor and scaled up for 1920x1080, one colour palette, and the same buttons, inputs, tables, and status messages. Screens tag widgets with properties instead of using inline stylesheets.

The UI is sized for the monitor it opens on (the screen under the mouse/touch point at start-up, otherwise the primary screen) and opens maximised there. If several monitors are connected and the wrong one is picked, set either of these before starting:

```bash
CLINIC_SCREEN=1        # screen index (0, 1, ...) or Qt screen name
CLINIC_UI_SCALE=1.0    # fixed size factor (1.0 suits 1366x768, ~1.24 suits 1920x1080)
```

If a window is ever smaller than a screen needs, that screen scrolls rather than being cut off.

### `patient_repository.py`

Read-only access to the Airtable `Patients` table, shared by the lookup screen. It exposes only search and lookup methods - no create, update, or delete.

### `printer_engine.py`

Generates and prints the patient identification label.

The printer-specific documentation file is intentionally left empty for project-specific completion:

```text
PRINT_ENGINE_README.md
```

### `config.py`

Loads Airtable credentials from environment variables or supported `.env` locations.

## Airtable Table

The patient screens use:

```text
Patients
```

Expected fields include:

```text
Name
Language
Gender
ID Type
Date of Birth
Phone
Emergy contact
City \ Unhoused
Referred by
Notes
Manual ID
Personal ID
```

`Personal ID` is generated and maintained in Airtable. A patient without a `Personal ID` cannot have a card printed.

## Patient Card

The QR code contains only the raw patient ID. It does not contain the complete patient record.

The default print flow uses:

```text
CUPS queue: brotherql700
```

Generated image files are stored next to the patient code and should normally not be committed:

```text
last_patient_label.png
```

## Dependencies

```bash
python3 -m pip install PyQt5 pyairtable python-dotenv qrcode Pillow
```

The printer also requires CUPS and the `lp` command.
