// Actual schema/query compatible with MongoDB and mongomock demo.
// db = shramii_demo, collection = decision_logs
db.decision_logs.find({requires_human: true}, {visit_id:1, decision:1, reason:1, _id:0});
db.decision_logs.findOne({event_id:"event-6"}, {_id:0});
