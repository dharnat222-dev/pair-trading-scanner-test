import os
import socket
import sys
import time
import requests
import pyotp

HOST = "apiconnect.angelone.in"

required = ["ANGEL_API_KEY", "ANGEL_CLIENT_ID", "ANGEL_PASSWORD", "ANGEL_TOTP_SECRET"]
missing = [name for name in required if not os.getenv(name)]
if missing:
    print("MISSING_GITHUB_SECRETS:", ", ".join(missing))
    sys.exit(2)

print("STEP 1/4: DNS lookup")
try:
    addresses = sorted({item[4][0] for item in socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM)})
    print("DNS_OK:", ", ".join(addresses))
except Exception as exc:
    print("DNS_FAILED:", type(exc).__name__, str(exc)[:180])
    sys.exit(1)

print("STEP 2/4: HTTPS reachability")
try:
    response = requests.get("https://" + HOST, timeout=(10, 15))
    print("HTTPS_REACHABLE; HTTP_STATUS:", response.status_code)
except Exception as exc:
    print("HTTPS_FAILED:", type(exc).__name__, str(exc)[:180])
    sys.exit(1)

print("STEP 3/4: SmartAPI login (up to 3 attempts)")
try:
    from SmartApi import SmartConnect
except Exception as exc:
    print("SMARTAPI_IMPORT_FAILED:", type(exc).__name__, str(exc)[:180])
    sys.exit(1)

api_key = os.environ["ANGEL_API_KEY"]
client_id = os.environ["ANGEL_CLIENT_ID"]
password = os.environ["ANGEL_PASSWORD"]
totp_secret = os.environ["ANGEL_TOTP_SECRET"]

smart = None
session = None
for attempt in range(1, 4):
    try:
        smart = SmartConnect(api_key=api_key)
        otp = pyotp.TOTP(totp_secret).now()
        session = smart.generateSession(client_id, password, otp)
        if not session or session.get("status") is not True or not session.get("data"):
            message = (session or {}).get("message", "No session data")
            raise RuntimeError("Login rejected: " + str(message)[:160])
        print("ANGEL_LOGIN_SUCCESS")
        break
    except Exception as exc:
        print(f"LOGIN_ATTEMPT_{attempt}_FAILED:", type(exc).__name__, str(exc)[:180])
        if attempt < 3:
            time.sleep(8 * attempt)

if not session or not session.get("data"):
    print("ANGEL_LOGIN_FAILED_AFTER_3_ATTEMPTS")
    sys.exit(1)

print("STEP 4/4: Profile verification")
try:
    profile = smart.getProfile(session["data"]["refreshToken"])
    if not profile or profile.get("status") is not True:
        raise RuntimeError("Profile verification was not successful")
    print("ANGEL_PROFILE_SUCCESS")
except Exception as exc:
    print("PROFILE_FAILED:", type(exc).__name__, str(exc)[:180])
    sys.exit(1)

try:
    smart.terminateSession(client_id)
except Exception:
    pass
print("ANGEL_CONNECTION_TEST_PASSED")
