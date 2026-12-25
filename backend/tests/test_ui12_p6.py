"""UI12 P6: copy returned by the backend."""
from app.hardware.service import ome_text


def test_common_ome_messages_are_vietnamese():
    assert ome_text("PSU.Slot.1: Power supply 1 is not receiving input power.") == "PSU.Slot.1: nguồn 1 không có điện vào"
    assert ome_text("Fan.Embedded.4: Fan 4 RPM is less than the lower warning threshold.") == "Fan.Embedded.4: quạt 4 quay dưới ngưỡng"


def test_unknown_message_stays_as_the_vendor_wrote_it():
    assert ome_text("Correctable memory error rate exceeded.") == "Correctable memory error rate exceeded."
