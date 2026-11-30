"""Fixed synthetic evaluation data. Holdout wording is separate from profile construction."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Example:
    category: str | None
    sections: tuple[str, ...]


def example(category, *sections):
    return Example(category, sections)


DEVELOPMENT = (
    example("D01-wireless-networking", "Survey roaming behaviour as staff move between radios on adjacent floors."),
    example("D02-backup-and-disaster-recovery", "Restore yesterday's replica to a clean host and verify the recovered files."),
    example("D03-identity-and-access-management", "Grant the minimum permissions required for each job function and revoke unused rights."),
    example("D04-exchange-online", "Review the cloud mailbox retention settings and test delivery for shared inboxes."),
    example("D05-macos-administration", "Push operating system updates to the Mac fleet and verify the restart deadline."),
    example("D06-databases-and-sql", "The slow relational query scanned all rows until we added an index over the join keys."),
    example("D07-ups-and-power-distribution", "Measure how long the battery supports the equipment during a mains outage."),
    example("D08-technology-cost-optimization", "Estimate the total lifecycle expense of replacing subscriptions with one consolidated contract."),
    example(None, "The team brought lunch to the picnic and played games on the grass."),
    example(None, "See the image and repeat the previous step."),
)

# Separate wording and scenarios. Do not use these cases to adjust provider thresholds.
HOLDOUT = (
    example("D01-ip-addressing-and-subnetting", "Allocate a separate prefix to every floor and reserve enough addresses for expansion."),
    example("D01-fiber-optics-and-structured-cabling", "Measure optical loss through the patch leads before certifying the cable run."),
    example("D02-group-policy", "After sign-in the domain clients should apply the centrally inherited desktop restrictions."),
    example("D02-virtualization-and-containers", "Allocate computer memory to isolated guests and use snapshots before changes to their host."),
    example("D03-endpoint-security", "Isolate the affected laptop and collect agent alerts about a suspicious running process."),
    example("D03-security-monitoring", "Correlate alerts across identity and endpoint data to identify recurring detection events."),
    example("D04-google-workspace", "Limit sharing outside the organisation for teams in the collaboration tenant."),
    example("D04-enterprise-print-management", "Hold jobs until employees identify themselves at any nearby printer."),
    example("D05-apple-school-manager", "Synchronize the student directory with the classroom device management tenant before classes start."),
    example("D05-device-enrollment-and-provisioning", "During initial setup an assigned profile should apply to each factory-new device."),
    example("D06-data-cleaning-and-transformation", "Convert inconsistent dates to one format and replace missing readings before analysis."),
    example("D06-data-analytics-and-visualization", "Show the monthly trend with confidence intervals and annotate changes to the reporting method."),
    example("D07-rack-and-equipment-management", "Reserve mounting space for future hardware and label every equipment position in the cabinet."),
    example("D07-cooling-and-environmental-monitoring", "Record humidity and air intake temperatures on both aisles after changing fan speed."),
    example("D08-procurement-and-vendor-management", "Compare supplier responses against contract criteria and record why bids were rejected."),
    example("D08-lessons-learned", "Capture what worked in the pilot and agree how to avoid repeating mistakes in the next project."),
    example("D02-dns-and-dhcp", "Reserve addresses centrally and verify clients obtain the expected name and resolver settings."),
    example("D06-workflow-automation", "When the form is submitted, route its approval to a manager and notify the requester."),
    example(None, "Please confirm the room booking and bring printed copies of the meeting agenda."),
    example(None, "The photographer recorded reflections in the courtyard after rainfall."),
    example(None, "No result is available yet. Ask the author for the missing information."),
    example(None, "See screenshot."),
    example(None, "The notes separately describe provisioning devices through Microsoft Intune.",
            "They also describe testing UPS battery runtime in a simulated power outage."),
    example(None, "Our next step is to compare three options, review the costs and write an update for management."),
)

# Separately report preservation on explicit terms that the baseline can classify.
CONTINUITY = (
    example("D01-vlans-and-network-design", "Set the access VLAN and verify the native VLAN after changing switchport mode trunk."),
    example("D02-dns-and-dhcp", "Review DHCP lease duration and test the DHCP relay on the lab subnet."),
    example("D03-identity-and-access-management", "Use identity federation and role-based access control to enforce least privilege."),
    example("D04-xerox-workplace-cloud", "The Xerox Workplace Cloud connector shows the current service registration."),
    example("D05-microsoft-intune", "The Intune compliance report groups devices by the configured policy."),
    example("D06-databases-and-sql", "Review database indexing and rewrite the SQL join before testing again."),
    example("D07-ups-and-power-distribution", "Check rack PDU load and UPS battery runtime before the planned maintenance."),
    example("D08-technology-project-management", "Update the project risk register and the work breakdown structure."),
)
