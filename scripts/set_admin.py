"""Grant the admin role:  python -m scripts.set_admin <firebase-uid>
The user must sign out/in (or refresh the ID token) for the claim to appear."""
import sys

from firebase_admin import auth

from app.firebase_client import init_firebase

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m scripts.set_admin <uid>")
    init_firebase()
    auth.set_custom_user_claims(sys.argv[1], {"role": "admin"})
    print("admin role granted to", sys.argv[1])
