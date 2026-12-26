import os
import socket
import sys
import time
import requests
import pyotp

HOSTS = ["apiconnect.angelone.in", "apiconnect-v2.angelone.in"]
required = ["ANGEL_API_KEY", "ANGEL_CLIENT_ID", "ANGEL_PASSWORD", "ANGEL_TOTP_SECRET"]
missing = [name for name in required if not os.getenv(name)]
if missing:
    print("MISSING_GITHUB_SECRETS:", ", ".join(missing))
    sys.exit(2)

reachable = []
for host in HOSTS:
    print(f"CONNECTIVITY_TEST: {host}")
    try:
        addresses = sorted({item[4][0] for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})
        print(f"DNS_OK {host}:", ", ".join(addresses))
    except Exception as exc:
        print(f"DNS_FAILED {host}:", type(exc).__name__, str(exc)[:140])
        continue
    try:
        response = requests.get("https://" + host, timeout=(8, 10))
        print(f"HTTPS_REACHABLE {host}; HTTP_STATUS:", response.status_code)
        reachable.append(host)
    except Exception as exc:
        print(f"HTTPS_FAILED {host}:", type(exc).__name__, str(exc)[:180])

if not reachable:
    print("ANGEL_ENDPOINTS_UNREACHABLE")
    sys.exit(1)

if "apiconnect.angelone.in" not in reachable:
    print("V2_ENDPOINT_REACHABLE_BUT_SMARTAPI_SDK_DEFAULT_IPV4_ENDPOINT_UNREACHABLE")
    print("LOGIN_NOT_ATTEMPTED: SDK endpoint compatibility must be handled before login.")
    sys.exit(3)

print("STEP 2: SmartAPI login (up to 3 attempts)")
try:
    from SmartApi import SmartConnect
except Exception as exc:
    print("SMARTAPI_IMPORT_FAILED:", type(exc).__name__, str(exc)[:180])
    sys.exit(1)

smart = None
session = None
for attempt in range(1, 4):
    try:
        smart = SmartConnect(api_key=os.environ["ANGEL_API_KEY"])
        otp = pyotp.TOTP(os.environ["ANGEL_TOTP_SECRET"]).now()
        session = smart.generateSession(os.environ["ANGEL_CLIENT_ID"], os.environ["ANGEL_PASSWORD"], otp)
        if not session or session.get("status") is not True or not session.get("data"):
            raise RuntimeError("Login rejected: " + str((session or {}).get("message", "No session data"))[:140])
        print("ANGEL_LOGIN_SUCCESS")
        break
    except Exception as exc:
        print(f"LOGIN_ATTEMPT_{attempt}_FAILED:", type(exc).__name__, str(exc)[:180])
        if attempt < 3:
            time.sleep(8 * attempt)

if not session or not session.get("data"):
    print("ANGEL_LOGIN_FAILED_AFTER_3_ATTEMPTS")
    sys.exit(1)

try:
    profile = smart.getProfile(session["data"]["refreshToken"])
    if not profile or profile.get("status") is not True:
        raise RuntimeError("Profile verification was not successful")
    print("ANGEL_PROFILE_SUCCESS")
except Exception as exc:
    print("PROFILE_FAILED:", type(exc).__name__, str(exc)[:180])
    sys.exit(1)

try:
    smart.terminateSession(os.environ["ANGEL_CLIENT_ID"])
except Exception:
    pass
print("ANGEL_CONNECTION_TEST_PASSED")
