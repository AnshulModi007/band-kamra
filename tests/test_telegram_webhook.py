"""
Tests for the Telegram sign-up conversation.

boto3 is replaced by a small in-memory stand-in, so these run offline and
never touch AWS or Telegram.

    python -m unittest discover -s tests -v
"""

import json
import os
import sys
import types
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "backend"))

SECRET = "test-webhook-secret"


class FakeTable:
    """Just enough of a DynamoDB Table for the webhook."""

    def __init__(self):
        self.items = {}

    def put_item(self, Item):
        self.items[Item["userId"]] = dict(Item)

    def get_item(self, Key):
        item = self.items.get(Key["userId"])
        return {"Item": dict(item)} if item else {}

    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues):
        item = self.items.setdefault(Key["userId"], {"userId": Key["userId"]})
        for part in UpdateExpression.replace("SET ", "", 1).split(","):
            name, placeholder = (x.strip() for x in part.split("="))
            item[name] = ExpressionAttributeValues[placeholder]


TABLE = FakeTable()


class FakeSecrets:
    def get_secret_value(self, SecretId):
        return {"SecretString": SECRET}


fake_boto3 = types.ModuleType("boto3")
fake_boto3.resource = lambda *_a, **_k: types.SimpleNamespace(Table=lambda _n: TABLE)
fake_boto3.client = lambda *_a, **_k: FakeSecrets()
sys.modules["boto3"] = fake_boto3
os.environ["WEBHOOK_SECRET_ID"] = "band-kamra/webhook"

import telegram_webhook as bot          # noqa: E402

CHAT = 6497361483
USER = f"tg:{CHAT}"


def update(text=None, location=None, secret=SECRET):
    message = {"chat": {"id": CHAT}}
    if text is not None:
        message["text"] = text
    if location is not None:
        message["location"] = location
    event = {"headers": {"x-telegram-bot-api-secret-token": secret},
             "body": json.dumps({"message": message})}
    response = bot.lambda_handler(event, None)
    body = json.loads(response["body"]) if response.get("body") else {}
    return response["statusCode"], body


class Security(unittest.TestCase):

    def test_rejects_missing_or_wrong_secret(self):
        self.assertEqual(update("/start", secret="")[0], 401)
        self.assertEqual(update("/start", secret="guess")[0], 401)


class Conversation(unittest.TestCase):

    def setUp(self):
        TABLE.items.clear()

    def walk_to_location_step(self):
        update("/start")
        update("Normal (3.5 × 3 m)")
        update("1 kg")
        return update("Darwaza khidki band")

    def test_full_signup_with_skip(self):
        status, body = update("/start")
        self.assertEqual(status, 200)
        self.assertEqual(body["method"], "sendMessage")
        self.assertIn("kamra", body["text"])
        self.assertFalse(TABLE.items[USER]["active"])

        self.walk_to_location_step()
        _, body = update(bot.SKIP)

        item = TABLE.items[USER]
        self.assertTrue(item["active"])
        self.assertEqual(item["step"], "done")
        self.assertEqual(item["ventilation"], "closed")
        self.assertIn("Ho gaya", body["text"])
        self.assertIn("angithi bujha dein", body["text"].lower())

    def test_location_is_rounded_for_privacy(self):
        self.walk_to_location_step()
        update(location={"latitude": 28.123456, "longitude": 75.987654})
        item = TABLE.items[USER]
        self.assertEqual(item["lat"], "28.12")
        self.assertEqual(item["lon"], "75.99")
        self.assertTrue(item["active"])

    def test_unrecognised_answer_repeats_the_question(self):
        update("/start")
        _, body = update("my room is big")
        self.assertEqual(TABLE.items[USER]["step"], "room")
        self.assertIn("keyboard", body["reply_markup"])

    def test_stop_deactivates(self):
        self.walk_to_location_step()
        update(bot.SKIP)
        update("/stop")
        self.assertFalse(TABLE.items[USER]["active"])

    def test_unfinished_signup_is_never_active(self):
        update("/start")
        update("Bada (4.5 × 4 m)")
        self.assertFalse(TABLE.items[USER]["active"])

    def test_non_message_updates_are_acknowledged(self):
        event = {"headers": {"x-telegram-bot-api-secret-token": SECRET},
                 "body": json.dumps({"edited_message": {}})}
        self.assertEqual(bot.lambda_handler(event, None)["statusCode"], 200)



class ListenNow(unittest.TestCase):
    """The "Abhi suno" button: the nightly voice note, on demand."""

    def setUp(self):
        TABLE.items.clear()
        self.sent = []
        self._real = bot.send_voice_now
        bot.send_voice_now = lambda chat, item: self.sent.append(chat) or "sent"

    def tearDown(self):
        bot.send_voice_now = self._real

    def signed_up(self):
        update("/start"); update("Normal (3.5 × 3 m)"); update("1 kg")
        update("Darwaza khidki band")
        return update(bot.SKIP)[1]

    def test_button_is_offered_after_signup(self):
        body = self.signed_up()
        self.assertEqual(body["reply_markup"]["keyboard"], [[bot.LISTEN]])

    def test_sends_once_then_cools_down(self):
        self.signed_up()
        update(bot.LISTEN)
        _, body = update("/suno")
        self.assertEqual(self.sent, [CHAT])
        self.assertIn("minute", body["text"])

    def test_needs_a_finished_signup(self):
        update("/start")
        _, body = update(bot.LISTEN)
        self.assertEqual(self.sent, [])
        self.assertIn("/start", body["text"])

    def test_voice_text_uses_this_room(self):
        import reminder
        minutes, _ = reminder.minutes_to_danger(
            {"length_m": "3.5", "width_m": "3.0", "height_m": "3.0",
             "fuel_mass_kg": "1.2", "ventilation": "closed"})
        self.assertEqual(minutes, 19)
        self.assertIn("19 मिनट", reminder.build_message(minutes))


if __name__ == "__main__":
    unittest.main()
