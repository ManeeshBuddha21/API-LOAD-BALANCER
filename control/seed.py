
from models import SessionLocal, User, Service, ServiceEndpoint, init_db

def run():
    init_db()
    with SessionLocal() as s:
        if not s.query(User).filter_by(email="admin@example.com").first():
            u = User(email="admin@example.com")
            u.set("admin123")
            s.add(u)
        if not s.query(Service).filter_by(name="compute").first():
            svc = Service(name="compute", algo="weighted_round_robin")
            s.add(svc); s.flush()
            s.add_all([ServiceEndpoint(service_id=svc.id, url="http://svc_py:7001", weight=3),
                       ServiceEndpoint(service_id=svc.id, url="http://svc_node:7002", weight=1)])
        s.commit()
    print("Seed completed.")

if __name__ == "__main__":
    run()
