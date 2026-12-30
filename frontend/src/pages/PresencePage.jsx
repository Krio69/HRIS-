import PresenceCard from "../components/PresenceCard.jsx";
import PageHeader from "../components/PageHeader.jsx";

export default function PresencePage() {
  return (
    <div className="space-y-6">
      <PageHeader
        icon="clock"
        eyebrow="Employee workspace"
        title="Online Check-In / Check-Out"
        description="All times are shown in Nepal time."
      />
      <PresenceCard showHistory />
    </div>
  );
}
