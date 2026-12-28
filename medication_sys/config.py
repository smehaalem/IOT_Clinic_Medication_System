# ==========================================
# Smart Clinic Kiosk - Configuration Module
# ==========================================

import os
from dotenv import load_dotenv

load_dotenv()

# Medicine system Airtable base (stock, history, users, catalog).
AIRTABLE_TOKEN = os.getenv("AIRTABLE_TOKEN")
BASE_ID = os.getenv("BASE_ID")

# Clinic / patient system Airtable base (patients, mock patients).
CLINIC_AIRTABLE_TOKEN = os.getenv("CLINIC_AIRTABLE_TOKEN")
CLINIC_BASE_ID = os.getenv("CLINIC_BASE_ID")


TABLE_AVAILABLE_STOCK = "Available Stock"
TABLE_DISPENSED_HISTORY = "History"
TABLE_SYSTEM_USERS = "Users"
TABLE_SYSTEM_MOCK = "Mock"