import { useI18n } from "../i18n";
import { PlanManager } from "./PlanManager";

/** Health plan tab: medicines with dose and reminder times, foods, activities, restrictions, appointments. */
export default function Plan() {
  const { t } = useI18n();
  return (
    <>
      <h1 className="status-title">{t("planT")}</h1>
      <p className="hint">{t("planS")}</p>
      <PlanManager />
    </>
  );
}
