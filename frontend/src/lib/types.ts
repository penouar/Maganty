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
  actions: ActionView[];
};
export type Reading = { heart_rate: number; oxygen: number; time: string; latitude: number | null; longitude: number | null };
export type PatientState = {
  language: string; color: "green" | "orange" | "red"; latest_reading: Reading | null; patient_name: string;
  caregivers: string[]; paused: boolean; idle_message: string; alert: PatientAlert | null; max_questions: number;
  call_consent: boolean; onboarded: boolean;
};
export type Notification = {
  notification_id: number; kind: string; title: string; body: string; priority: "normal" | "emergency";
  data: { patient?: string; category?: string; reasons?: string[] }; alert_id: number | null;
  created_at: string; delivered_at: string | null; seen_at: string | null; acknowledged_at: string | null;
};
export type CaregiverPatient = { user_id: number; name: string; phone: string; paused: boolean; latest_reading: Reading | null };
export type CaregiverAlert = {
  alert_id: number; patient: { name: string; phone: string }; time: string; category: string; preview: string;
  readings: { heart_rate: number; oxygen: number };
  symptoms: { question: string; answer: string; key: string; source: string | null; transcript: string | null }[];
  uncertain: boolean; why_alerted: string | null; stop_reason: string | null;
  medical_context: { type: string; item: string }[] | null;
  location: { latitude: number; longitude: number; map_url: string } | null;
  next_step: string; guidance_status: string; reasons: string[]; outcome: string | null; trigger_source: string;
  escalated: boolean; seconds_left: number | null; call_status: string | null; state: AlertState;
  status: { value: string; label: string; acknowledged_by_me: boolean } | null;
};
export type PublicConfig = {
  app_env: string; dev_tools: boolean; languages: string[]; model_provider: string; demo_accounts: boolean;
  password_min: number; show_reset_link: boolean;
};
export type DemoAccount = { email: string; name: string; role: "patient" | "caregiver" | "doctor"; about: string };
