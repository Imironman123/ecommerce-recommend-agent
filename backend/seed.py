"""初始化示例数据：分类、商品、知识库文档"""
import asyncio
import logging
from sqlalchemy import select, func
from database import engine, Base, async_session_factory
from models import Category, Product, KnowledgeDocument

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("seed")

CATEGORIES = [
    ("Electronics", "💻", 1), ("Audio", "🎧", 2), ("Phones", "📱", 3),
    ("Computers", "🖥️", 4), ("Fashion", "👕", 5), ("Home", "🏠", 6),
]

PRODUCTS = [
    # (name, brand, price, original_price, category, rating, sales, stock, description)
    ("iPhone 15 Pro", "Apple", 7999, 8999, "Phones", 4.8, 3200, 120,
     "A17 Pro chip, titanium frame, 48MP camera, USB-C."),
    ("Xiaomi 14", "Xiaomi", 3999, 4299, "Phones", 4.7, 5100, 300,
     "Snapdragon 8 Gen 3, Leica optics, 120Hz display."),
    ("Samsung Galaxy S24", "Samsung", 5499, 5999, "Phones", 4.6, 2100, 80,
     "Galaxy AI, 50MP camera, 120Hz AMOLED, 7-year updates."),
    ("Huawei Mate 60 Pro", "Huawei", 6499, 6999, "Phones", 4.7, 2600, 60,
     "Kirin 9000s, satellite calling, XMAGE camera."),
    ("Redmi K70", "Xiaomi", 2499, 2799, "Phones", 4.5, 7800, 500,
     "2K display, Snapdragon 8 Gen 2, 120W fast charge."),
    ("Sony WH-1000XM5", "Sony", 2399, 2999, "Audio", 4.8, 4300, 150,
     "Industry-leading noise cancellation, 30h battery, LDAC."),
    ("Bose QuietComfort 45", "Bose", 1799, 2299, "Audio", 4.6, 2900, 90,
     "Balanced ANC, comfortable fit, 24h battery."),
    ("Apple AirPods Pro 2", "Apple", 1899, 1999, "Audio", 4.7, 6200, 200,
     "Adaptive ANC, transparency mode, USB-C, H2 chip."),
    ("Edifier W820NB Plus", "Edifier", 399, 499, "Audio", 4.4, 8800, 600,
     "Hybrid ANC on a budget, 49h battery, hi-res audio."),
    ("MacBook Air M3", "Apple", 8999, 9499, "Computers", 4.8, 1800, 70,
     "M3 chip, 13.6-inch Liquid Retina, 18h battery, fanless."),
    ("ThinkPad X1 Carbon Gen 12", "Lenovo", 10999, 11999, "Computers", 4.6, 900, 40,
     "Intel Core Ultra 7, 14-inch 2.8K OLED, 1.09kg."),
    ("ASUS ROG Zephyrus G14", "ASUS", 9999, 10999, "Computers", 4.5, 1200, 55,
     "Ryzen 9, RTX 4060, 14-inch 165Hz, 1.5kg."),
    ("iPad Air 11", "Apple", 4799, 4999, "Electronics", 4.7, 2400, 110,
     "M2 chip, 11-inch Liquid Retina, Apple Pencil Pro support."),
    ("Xiaomi Pad 6", "Xiaomi", 2199, 2499, "Electronics", 4.5, 3600, 260,
     "144Hz 2.8K display, Snapdragon 870, slim metal body."),
    ("Uniqlo Ultra Light Down Jacket", "Uniqlo", 599, 799, "Fashion", 4.4, 12000, 800,
     "Lightweight packable down jacket for winter."),
    ("MUJI Aroma Diffuser", "MUJI", 299, 399, "Home", 4.3, 5400, 400,
     "Ultrasonic aroma diffuser with warm light."),
]

KNOWLEDGE = [
    ("Wireless Earbuds Buying Guide", "Key factors: battery life, noise cancellation, comfort, "
     "sound quality, IPX rating for sports. For commuting, ANC is worth paying for.", "guide"),
    ("Smartphone Comparison 2026", "Flagship phones: camera quality, processor speed, battery, "
     "display refresh rate, 5G support. iPhone excels at video; Android flagships lead in zoom and charging.", "comparison"),
    ("Mechanical Keyboard Guide", "Switch types: Linear (Cherry MX Red), Tactile (Brown), Clicky (Blue). "
     "Keycap material matters for feel and durability.", "guide"),
    ("Laptop Buying Guide 2026", "Consider: CPU generation, RAM (16GB min), SSD speed, display quality, "
     "weight, battery life. Thin-and-light for office; discrete GPU for gaming and creative work.", "guide"),
    ("Audio Equipment Review", "Headphones vs earbuds vs speakers: use case determines best choice. "
     "ANC worth it for commuters. Open-back headphones sound wider but leak sound.", "review"),
    ("Headphone Noise Cancellation Explained", "ANC works best on low-frequency constant noise such as "
     "engine rumble. Battery life drops with ANC on. Fit and earcup seal strongly affect passive isolation.", "guide"),
    ("Phone Buying Guide 2026", "Budget 2000-3000 yuan: prioritize chipset and display. 4000-6000: "
     "camera and build quality. Above 6000: ecosystem, materials, long-term software support.", "guide"),
    ("Tablet Buying Guide", "For note-taking and reading, 11-inch is the sweet spot. Check stylus support "
     "and screen refresh rate. Cellular is only worth it if you travel often.", "guide"),
]


async def seed():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_factory() as db:
        # 分类
        existing = (await db.execute(select(func.count(Category.id)))).scalar()
        cat_map = {}
        if existing == 0:
            for name, icon, order in CATEGORIES:
                c = Category(name=name, icon=icon, sort_order=order)
                db.add(c); cat_map[name] = c
            await db.flush()
            logger.info("Seeded %d categories", len(CATEGORIES))
        else:
            cats = (await db.execute(select(Category))).scalars().all()
            cat_map = {c.name: c for c in cats}

        # 商品
        existing = (await db.execute(select(func.count(Product.id)))).scalar()
        if existing == 0:
            for name, brand, price, orig, cat, rating, sales, stock, desc in PRODUCTS:
                db.add(Product(name=name, brand=brand, price=price, original_price=orig,
                               category_id=cat_map[cat].id, rating=rating, sales_count=sales,
                               stock=stock, description=desc, review_count=sales // 10,
                               attributes={"source": "seed"}))
            logger.info("Seeded %d products", len(PRODUCTS))

        # 知识库文档
        existing = (await db.execute(select(func.count(KnowledgeDocument.id)))).scalar()
        if existing == 0:
            for title, content, cat in KNOWLEDGE:
                db.add(KnowledgeDocument(title=title, content=content, category=cat))
            logger.info("Seeded %d knowledge documents", len(KNOWLEDGE))

        await db.commit()

    await engine.dispose()
    logger.info("Seed complete")


if __name__ == "__main__":
    asyncio.run(seed())
