import os
from sqlalchemy import select
from app.db import SessionLocal
from app.models import User, Category, Product, Cart, Wallet
from app.security import hash_password

CATEGORIES=[('Ordinateurs portables','portables'),('Souris','souris'),('Claviers','claviers'),('Casques audio','audio'),('Écrans','ecrans'),('SSD','ssd'),('Accessoires','accessoires')]
PRODUCTS=[
('NovaBook Air 14',899000,14,0,'laptop','Coup de cœur','Intel Core i5 · 16 Go · SSD 512 Go'),
('NovaBook Pro 14',1299000,8,0,'laptop','Performance','Intel Core i7 · 32 Go · SSD 1 To'),
('Orbit Wireless',34900,45,1,'mouse','Bestseller','Sans fil · 2400 DPI · USB-C'),
('Orbit Precision',59900,22,1,'mouse','','Capteur 12000 DPI · 6 boutons'),
('Keystone TKL',79900,30,2,'keyboard','Nouveau','Mécanique · AZERTY · Format compact'),
('Keystone Studio',109900,18,2,'keyboard','','Bluetooth · Switches silencieux'),
('Pulse Studio',119900,25,3,'headset','Sélection','Sans fil · Autonomie 40 h'),
('Pulse Focus',169900,12,3,'headset','','Réduction de bruit · USB-C'),
('Horizon 27',249900,16,4,'monitor','Immersion','27 pouces · QHD · 144 Hz'),
('Velocity NVMe 1 To',89900,40,5,'ssd','','M.2 · PCIe 4.0 · 1 To'),
('Velocity NVMe 2 To',149900,20,5,'ssd','','M.2 · PCIe 4.0 · 2 To'),
('Connect Hub 7-en-1',49900,35,6,'hub','Essentiel','USB-C · HDMI · SD · USB 3.0')]

def seed():
    with SessionLocal.begin() as db:
        if db.scalar(select(Category.id).limit(1)) is None:
            cats=[Category(name=n,slug=s) for n,s in CATEGORIES];db.add_all(cats);db.flush()
            for index,(name,price,stock,cat,image,badge,spec) in enumerate(PRODUCTS,1):
                db.add(Product(sku=f'NOVA-{index:04}',name=name,price_cents=price,stock=stock,category_id=cats[cat].id,image=f'/static/images/{image}.png',badge=badge,description=f'{name} accompagne votre quotidien avec une conception soignée et des performances fiables. {spec}. Produit fictif, visuel illustratif.',specs={'Caractéristiques':spec,'Garantie fictive':'2 ans','Collection':'NOVA Essentials'}))
        for email,name,pwd,admin in [('demo@novatech.local','Amine',os.getenv('DEMO_PASSWORD','NovaDemo2026!'),False),('prof@racelab.local','Professeur',os.getenv('ADMIN_PASSWORD','RaceLab2026!'),True)]:
            if db.scalar(select(User.id).where(User.email==email)) is None:
                user=User(email=email,name=name,password_hash=hash_password(pwd),is_admin=admin);db.add(user);db.flush()
                db.add_all([Cart(user_id=user.id),Wallet(user_id=user.id,balance_cents=2500000)])

if __name__=='__main__': seed()
