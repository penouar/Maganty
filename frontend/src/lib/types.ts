export type Choice = { value: string; label: string };
export type Recipient = { name: string; status: "not_delivered" | "delivered" | "seen" | "acknowledged" };
export type ActionView = {
  action_id: number; tool: "send_caregiver_alert" | "place_call"; status: string; label: string; attempts: number;
  approval: string | null; caregivers_notified: number; acknowledged_by: number; recipients: Recipient[];
};
export type AlertState = "asking" | "awaiting_approval" | "cancel_window" | "awaiting_caregiver" | "calling" | "closed";
export type PatientAlert = {
  alert_id: number; state: AlertState; outcome: "false_alarm" | "need_doctor" | "notify_caregiver" | "emergency" | null;
  trigger_source: string; acknowledged_by: string[]; stop_reason: string | null; uncertain: boolean; escalated: boolean;
  message: string | null; seconds_left: number | null;
  question: { qa_id: number; text: string; choices: Choice[]; number: number } | null;
  answers_recorded: number; speaking: boolean; pause_left_seconds: number; last_answer_recorded: string | null;
  actions: ActionView[]; on_the_way: string[]; reasons: string[];
};
export type Reading = { heart_rate: number; oxygen: number; time: string; latitude: number | null; longitude: number | null };
export type PatientState = {
  language: string; color: "green" | "orange" | "red"; latest_reading: Reading | null; patient_name: string;
  caregivers: string[]; paused: boolean; idle_message: string; alert: PatientAlert | null; max_questions: number;
  call_consent: boolean; onboarded: boolean;
  caregiver_status: ({ name: string; relationship: string | null } & Reachability)[]; doctor_requests: number;
  reminders: ReminderView[]; remeasure: boolean;
};
export type ReminderView = { reminder_id: number; kind: "medicine" | "restriction" | "appointment" | "attended"; title: string;
  due_at: string; status: string; actions: string[] };
export type PlanItem = { plan_id: number; item_type: "medicine" | "food_eat" | "food_avoid" | "activity_avoid" | "restriction";
  item: string; dose: string | null; times: string[]; notes: string | null };
export type AppointmentView = { appointment_id: number; title: string; at: string; place: string | null; notes: string | null; attended: boolean | null };
export type Reachability = { live: boolean; last_seen: string | null; notifications: string | null; reachable: boolean };
export type CaregiverLinkView = {
  link_id: number; status: "pending" | "accepted" | "declined" | "expired"; relationship: string | null; priority: number;
  share_location: boolean; share_medical_context: boolean; share_history: boolean; created_at: string | null;
  caregiver: { user_id: number; name: string; phone: string; email: string } | null;
  invite: { code: string; url: string; expires_at: string | null } | null; reachability: Reachability | null;
};
export type DoctorLinkView = { link_id: number; status: "pending" | "accepted"; doctor: { name: string; email: string; phone: string }; created_at: string | null };
export type HistoryItem = {
  alert_id: number; time: string; closed_at: string | null; trigger_source: string; outcome: string | null; stop_reason: string | null;
  uncertain: boolean; escalated: boolean; readings: { heart_rate: number; oxygen: number }; reasons: string[];
  answers: { key: string; question: string; answer: string }[];
};
export type Notification = {
  notification_id: number; kind: string; title: string; body: string; priority: "normal" | "emergency";
  data: { patient?: string; category?: string; reasons?: string[] }; alert_id: number | null;
  created_at: string; delivered_at: string | null; seen_at: string | null; acknowledged_at: string | null;
};
export type CaregiverPatient = {
  user_id: number; name: string; phone: string; paused: boolean; latest_reading: Reading | null; relationship: string | null;
  shares: { location: boolean; medical_context: boolean; history: boolean };
};
export type Invitation = { link_id: number; patient: { user_id: number; name: string }; relationship: string | null; invited_at: string | null };
export type CaregiverAlert = {
  alert_id: number; patient: { name: string; phone: string }; time: string; category: string; preview: string;
  readings: { heart_rate: number; oxygen: number };
  symptoms: { question: string; answer: string; key: string; source: string | null; transcript: string | null;
    question_label?: string; answer_label?: string | null }[];
  uncertain: boolean; why_alerted: string | null; stop_reason: string | null;
  medical_context: { type: string; item: string }[] | null;
  location: { latitude: number; longitude: number; map_url: string } | null;
  next_step: string; guidance_status: string; reasons: string[]; outcome: string | null; trigger_source: string;
  escalated: boolean; seconds_left: number | null; call_status: string | null; state: AlertState;
  status: { value: string; label: string; acknowledged_by_me: boolean; on_my_way_by_me: boolean } | null;
  emergency_contact: { name: string | null; phone: string } | null;
};
export type PublicConfig = {
  app_env: string; dev_tools: boolean; languages: string[]; model_provider: string; demo_accounts: boolean;
  password_min: number; show_reset_link: boolean;
};
export type DemoAccount = { email: string; name: string; role: "patient" | "caregiver" | "doctor"; about: string };
