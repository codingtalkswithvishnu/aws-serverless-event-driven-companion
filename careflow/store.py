"""Two implementations of the same atomic domain/receipt/outbox commit."""
import sqlite3
from .domain import canonical, strict_json


class ConcurrentWrite(RuntimeError):
    pass


class SQLiteStore:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS items (pk TEXT PRIMARY KEY, body TEXT NOT NULL)")
        self.db.commit()

    def get(self, key):
        row = self.db.execute("SELECT body FROM items WHERE pk=?", (key,)).fetchone()
        return strict_json(row[0]) if row else None

    def commit(self, receipt, outbox, state, previous):
        with self.db:
            self.db.execute("INSERT INTO items VALUES (?,?)", (receipt["pk"], canonical(receipt)))
            if state:
                if previous:
                    changed = self.db.execute("UPDATE items SET body=? WHERE pk=? AND body=?",
                                              (canonical(state), state["pk"], canonical(previous))).rowcount
                    if changed != 1:
                        raise ConcurrentWrite("state changed during decision")
                else:
                    self.db.execute("INSERT INTO items VALUES (?,?)", (state["pk"], canonical(state)))
            if outbox:
                self.db.execute("INSERT INTO items VALUES (?,?)", (outbox["pk"], canonical(outbox)))

    def list_prefix(self, prefix):
        return [strict_json(row[0]) for row in self.db.execute(
            "SELECT body FROM items WHERE pk LIKE ? ORDER BY pk", (prefix + "%",))]


class DynamoStore:
    def __init__(self, client, table):
        from boto3.dynamodb.types import TypeSerializer, TypeDeserializer
        self.client, self.table = client, table
        self.serializer, self.deserializer = TypeSerializer(), TypeDeserializer()

    def encode(self, value):
        return {key: self.serializer.serialize(item) for key, item in value.items()}

    def get(self, key):
        result = self.client.get_item(TableName=self.table, Key={"pk": {"S": key}}, ConsistentRead=True)
        return {k: self.deserializer.deserialize(v) for k, v in result["Item"].items()} if "Item" in result else None

    def commit(self, receipt, outbox, state, previous):
        items = []
        for item in (receipt, outbox):
            if item:
                items.append({"Put": {"TableName": self.table, "Item": self.encode(item),
                                      "ConditionExpression": "attribute_not_exists(pk)"}})
        if state:
            put = {"TableName": self.table, "Item": self.encode(state)}
            if previous:
                put.update(ConditionExpression="#r = :r AND payloadHash = :h",
                           ExpressionAttributeNames={"#r": "revision"},
                           ExpressionAttributeValues=self.encode({":r": previous["revision"], ":h": previous["payloadHash"]}))
            else:
                put["ConditionExpression"] = "attribute_not_exists(pk)"
            items.append({"Put": put})
        try:
            self.client.transact_write_items(TransactItems=items)
        except self.client.exceptions.TransactionCanceledException as exc:
            # Re-read state only for a confirmed conditional-write race. Capacity,
            # validation and unknown cancellations belong to the delivery retry
            # path, preserving their original exception for diagnosis.
            codes = [reason.get("Code") for reason in exc.response.get("CancellationReasons", [])]
            if "ConditionalCheckFailed" in codes and all(
                code in {"None", "ConditionalCheckFailed"} for code in codes
            ):
                raise ConcurrentWrite("transaction condition changed; re-evaluate state") from exc
            raise
