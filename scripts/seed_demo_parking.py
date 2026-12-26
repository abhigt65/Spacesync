from app.firebase_client import init_firebase
from app.services.demo_seed import seed_demo_facility


if __name__ == "__main__":
    init_firebase()
    print(seed_demo_facility())
