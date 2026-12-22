# ShelfGuard
Track grocery stock expiry by batch. Runs on your own computer.

## Run it
1. Install Python 3.10+ and MongoDB Community Server, and make sure MongoDB is running.
2. In this folder:

       python -m venv venv
       venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
       pip install -r requirements.txt
       python app.py

3. Open http://127.0.0.1:5000

To use another database, set the MONGO_URI environment variable.

## Accounts
Create an account on first use. Each account sees only its own stock.

## Rules
- Expired: expiry date is before today
- Expiring soon: today to 7 days ahead
- Safe: more than 7 days ahead

## API
GET/POST /api/batches, PATCH/DELETE /api/batches/<id>
