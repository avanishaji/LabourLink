"""Starting data: all states and union territories, Kerala's districts, common skills."""

from django.db import migrations

STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa",
    "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal",
    # Union territories
    "Andaman and Nicobar Islands", "Chandigarh",
    "Dadra and Nagar Haveli and Daman and Diu", "Delhi", "Jammu and Kashmir",
    "Ladakh", "Lakshadweep", "Puducherry",
]

KERALA_DISTRICTS = [
    "Alappuzha", "Ernakulam", "Idukki", "Kannur", "Kasaragod", "Kollam", "Kottayam",
    "Kozhikode", "Malappuram", "Palakkad", "Pathanamthitta", "Thiruvananthapuram",
    "Thrissur", "Wayanad",
]

# A starting list. The admin can add or switch off skills at /admin/.
SKILLS = [
    "Carpentry", "Driving", "Electrical work", "Farm work", "General helper",
    "Masonry", "Painting", "Plumbing", "Tile work", "Welding",
]


def seed(apps, schema_editor):
    State = apps.get_model("core", "State")
    District = apps.get_model("core", "District")
    Skill = apps.get_model("core", "Skill")
    for name in STATES:
        State.objects.get_or_create(name=name)
    kerala = State.objects.get(name="Kerala")
    for name in KERALA_DISTRICTS:
        District.objects.get_or_create(state=kerala, name=name)
    for name in SKILLS:
        Skill.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [("core", "0001_reference_tables")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
