import { useI18n } from "../i18n";
import { PlanStep } from "./Onboarding";

/** Health plan tab. Phase F adds dose times, foods, activities, appointments and reminders. */
export default function Plan() {
  const { t } = useI18n();
  return (
    <>
      <h1 className="status-title">{t("planT")}</h1>
      <p className="hint">{t("planS")}</p>
      <PlanStep />
    </>
  );
}
