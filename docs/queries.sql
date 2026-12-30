-- Dispatch-ready schedule by technician; human_review holds are not dispatchable.
SELECT s.technician_id,t.name,s.visit_date,s.slot,s.visit_id,s.status
FROM final_schedule s JOIN technicians t ON t.id=s.technician_id
WHERE s.visit_date=to_char(current_date + 1,'YYYY-MM-DD')
  AND s.status IN ('confirmed','waitlist_confirmed')
ORDER BY s.technician_id,s.slot;
-- PostgreSQL pending audit outbox:
SELECT event_id,payload FROM audit_outbox WHERE delivered=0;
