"""Evidence for the public archive. See docs/annual/updates.md."""
import hashlib
import json
import re
from datetime import datetime

from .management.commands.seed_annual import source

# Label -> commit timestamp, commit SHA, digest of imported revisions.
BATCHES = {
    "Published in #862": (
        "2026-12-27T08:42:50-06:00", "788de4de47578126099a0108be582292f3b9049e",
        "a962ba1d059fc96f43d6d8079d200687cc6e809f917acaccc4d42a3db38f344b",
    ),
    "Approved selection of 34": (
        "2026-12-27T20:07:20-06:00", "51e360d4a5176076d55949dc79719dc2e798751e",
        "a66fd1e8ea59e6d791363d04e1160b06595ae289daffdd766bbfd3c0a148567b",
    ),
    "Historical chronicles I": (
        "2026-12-29T06:50:44-06:00", "26a76b39fb41e3af49e3dd497b43c629dd36363a",
        "5a2c3fb206a7d9c12c07a0088afe3d799adb5e0ccd965083a0843ef019319d83",
    ),
    "Historical chronicles II": (
        "2026-12-29T07:24:39-06:00", "1ff8e9247fc748cd1b914766f3b6db3afeef561b",
        "23dd51df22369126327276696139357e99a0bbc98261458ed329fe8111f92f6d",
    ),
    "Historical chronicles III": (
        "2026-12-29T08:06:13-06:00", "930eeffe0fc311543a3793cf0569227ded31f05b",
        "3a2b3fc99f2959a27597713eeb739e9da8aa8ebe75fd4c538d71a9a6f69f6688",
    ),
    "Historical chronicles IV": (
        "2026-12-29T08:22:42-06:00", "c71ea1500f791ed98860a1ce600ef636eaefaf66",
        "b5bd1b6534a4e2d187832184e9115616d5c5d9a99afda710fb32b1964806ab24",
    ),
    "Historical chronicles V": (
        "2026-12-29T08:35:56-06:00", "230a3016129fc95e2eedf687eaa5d80ad3ce1a5b",
        "d60ccd638831fa31403a9d58e51a81bd1792603fda1ec554aaf24cdbc4df9c2a",
    ),
    "Historical chronicles VI": (
        "2026-12-29T09:09:25-06:00", "bc10fb2a0a4e0a712e1999537ced169403663c9e",
        "79e05a5be368486d8a3757ae1e71c018d55543cbbcca5a4ac6ae3ad93f1581e1",
    ),
    "Historical chronicles VII": (
        "2026-12-29T09:25:23-06:00", "5d7a1fb519bbf2ff8111ee4d3380f4239518a7b7",
        "d52970fd901620bf9bfd05b14715a6fd337c4633cc54145e7d77751c18470c86",
    ),
    "Historical chronicles VIII": (
        "2026-12-29T09:53:01-06:00", "252dcf4c8fa539618301dcb4a76b1396dc734b79",
        "6869de7a863ba30b4d8858bea143a0d91bca0dc3537c3dad33f8b89e5234cd97",
    ),
    "Historical chronicles IX": (
        "2026-12-29T10:33:02-06:00", "f3aa3f331f083ef4828af625b9d19ecf8c16f6a3",
        "5fe6afde821c8413c8261aacf6cb5166dbfe547abb008489219086ca1200f490",
    ),
    "Historical chronicles X": (
        "2026-12-29T11:21:51-06:00", "51288d80b3fb0b7fbd6625bcfac626d437eae5f7",
        "671e3cc4b4f0153ab71222b65a533427d3bf9ec1b94341adf06010d6694eae0f",
    ),
    "Historical chronicles XI": (
        "2026-12-29T11:48:08-06:00", "c833a59d928fce50170ddb21cb2d10fa9b30407b",
        "93ade4d383cad351ea1a784a7f0fe4fe97a0763a69bf516ebc72d2716de890e4",
    ),
    "Historical chronicles XII": (
        "2026-12-29T12:29:51-06:00", "db5a435f03450236227efdb3bc09c5a267212b17",
        "fb908490e7102023d68373cd443b16194b530a46006d8346464eaba7625a60b0",
    ),
    "Historical chronicles XIII": (
        "2026-12-29T12:56:30-06:00", "b3293f0d02df4c14ae421f0b7b3d136487e93144",
        "f7e3e3e9d55b973510e806111a55a5a604d16a4a68505ed591aa28e569c02d02",
    ),
    "Historical chronicles XIV": (
        "2026-12-29T13:39:33-06:00", "64fa19b37a59c27b154b46e0f3599fb64726d519",
        "e285a4894061d7f6dd93c389092fa80b2e3984b84911d33be528c65830acc8ac",
    ),
    "Historical chronicles XV": (
        "2026-12-29T13:54:56-06:00", "e927e273d41887592ebc9f665cb62db4e032af85",
        "94f0e88a2b2e6dfdc5892e0d31cec50a42651200cf1443088139876ce3606846",
    ),
    "Historical chronicles XVI": (
        "2026-12-29T14:32:05-06:00", "5fed45c91bb8df3730eafabb9fade78fa194d69e",
        "3c17087ba575d2f621c1be57c7ab499051ccc92a920aa2386d39620d10594d10",
    ),
    "Historical chronicles XVII": (
        "2026-12-29T14:48:42-06:00", "35c79cbe525676714669a33f1de44d57eec9541c",
        "b6ae05af694d8cc94fa6cc2b9ec2dfb2ac07893f5639235ef06563bdc86d89d5",
    ),
    "Historical chronicles XVIII": (
        "2026-12-29T15:50:09-06:00", "2ac59f20d61c3943d79c7d516bfc22dce13fedc4",
        "4e9d23e7da5180707aec07ca7f2ea3bc732a120e775fb122dda3ef7314f518a1",
    ),
    "Historical chronicles XIX": (
        "2026-12-29T16:05:54-06:00", "ac24b7b00c0ba39491fe0a7cd2a74e35c5230869",
        "70408fc15ea89f7e78192aa9900400ee6fec20d2da031ef7577c71bc3a429e61",
    ),
    "Historical chronicles XX": (
        "2026-12-29T16:50:01-06:00", "a44e35bb95149b1a8d3ea7a8a3365e5366be48e7",
        "428ccc2440ed2d1d6ded2988ba959b307bdacf4f35e9643eae637a1a0c1b09fb",
    ),
    "Historical chronicles XXI": (
        "2026-12-29T17:37:13-06:00", "ecffbd52e594e41c08850b3af3b68e4fc2aef1a0",
        "fd131706302c80f245d86ea5b69e3b49e8e69598ca307a192094dc5bd2009be4",
    ),
    "Historical chronicles XXII": (
        "2026-12-29T19:22:58-06:00", "2acf3835e87a8a5c4a8bc3e98e9017291bb17ef9",
        "b96bf9a9d2881ec3030b15631c4f2d4eb14840cdf58162320dabef891dbb40b2",
    ),
    "Historical chronicles XXIII": (
        "2026-12-29T22:42:57-06:00", "328e2f62d94887e20bdd18f62ac7b0f49ddce626",
        "6f4fdb8d54196f4d40cff80243733a78527c79531900a469f06449394d8d5131",
    ),
    "Historical chronicles XXIV": (
        "2026-12-30T00:14:04-06:00", "0bf5c1b7a99a417c271f4a6430f4a31affc4be1c",
        "1b4f371498469db1723fe183ff793469674e0974e7f707957d242a24860ba60d",
    ),
    "Historical chronicles XXV": (
        "2026-12-30T12:16:11-06:00", "5e40b3cbcec35f1bb3f25e4a7f1b59b75acd576f",
        "cfc4d65a9cfd04fcb572938de786f3abbfc6cc42b30cd46deed63de992f4bc8c",
    ),
    "Historical chronicles XXVI": (
        "2026-12-30T21:43:43-06:00", "071247cd59e3479eb22caa04ce08f91c2563e1d5",
        "857aa93e9300340465183737718f0307150dc9f7f8cb9865423785b69f19e176",
    ),
    "Historical chronicles XXVII": (
        "2026-12-31T08:31:05+00:00", "cbcc2501ac5900c99419758a5efa591edd7c4041",
        "caac2b2908bc1e32ea8d2009a65cc0a8b4dfd021339637130e4e0e22bd3c25de",
    ),
    "Historical chronicles XXVIII": (
        "2026-12-31T15:16:49+00:00", "ffbff818a87dba8a0a1859c144800d3a08f654bb",
        "67ebd903203f37cabfa50eb4d61906a2ee0437037b143465b5a0aa41f7ebe1f5",
    ),
    "Tlatelolco · febrero": (
        "2026-12-31T15:54:35+00:00", "99fb8f6c5a79775954f986bc39213a50ab894e1d",
        "c67f41813f790ca0503d0000630f51802db059756965112984b1d87d5bd0a742",
    ),
    "Historical chronicles XXIX": (
        "2026-12-31T20:45:43+00:00", "14864628594d10a39f0d8223f1328f48fb23220a",
        "8d9fb76659f6c6552044c4280aa562f810f902e2f52c10224448281045a6b0c6",
    ),
    "Historical chronicles XXX": (
        "2026-12-31T21:51:37+00:00", "605d732503496b3ab65648157ffcb31bbdcb9341",
        "1f39450158d2639459aa2153c3f322ca42c3207e9c21bce27905327e29252c16",
    ),
    "Historical chronicles XXXI": (
        "2026-12-31T22:04:59+00:00", "21753bc08b108780489fbff357fe16e9259f6e76",
        "c9fa8ace549450554b914edb58039310214e210e8b606843b65a832550215fb1",
    ),
    "Historical chronicles XXXII": (
        "2026-12-31T22:17:21+00:00", "d720af4acdec20db43e698e31224779db3c8656f",
        "6835a27b9b2883504005019691595dd8ea9fbe29326783d02f05c1bc833f059d",
    ),
    "Historical chronicles XXXIII": (
        "2026-12-31T22:38:56+00:00", "cee69f306f1b985d0a5b0ca7803e1128f4735fc0",
        "4daa4a76845efcdf276c153e290b20cebe440f25f6b18b267c32ee9dfa9ddae1",
    ),
    "Historical chronicles XXXIV": (
        "2026-12-31T23:05:32+00:00", "9157ee6fcd10848a0c1234aa08752f0dba213098",
        "6f747ba8f75e99c01d1f2d58147d27dea088435a3f9752117e4c74fd6de039b2",
    ),
    "Historical chronicles XXXV": (
        "2026-12-31T23:30:25+00:00", "a075e3341864adb5768d96d28d73c40bf445a109",
        "e18724def8fc00b63b5ca23a51ff3b04eac2c53204ae24ec8426b523c9f4ba15",
    ),
    "Historical chronicles XXXVI": (
        "2026-12-31T23:36:09+00:00", "6890ab4cfc26b346897788660ab69d2fd6bdcf3f",
        "7153455de738ca0e9575cda978c9beb13fd3d423688f05a5261b4294e56ef39c",
    ),
    "Historical chronicles XXXVII": (
        "2026-12-31T23:57:49+00:00", "c54492f5843eefd9b951eb52a772d956c8d92292",
        "b8f703ea6bee4722b938bd6d816fee55a1b818d3ca2c6f58a3a3f477b75ad1f8",
    ),
    "Historical chronicles XXXVIII": (
        "2027-01-01T00:16:50+00:00", "b41fd619eb55d50e45315428c88be491d22d2c3c",
        "c47f80c323a59cfcb269b85fdab033d31d3524d97e34be9b688392a1967873e2",
    ),
    "Historical chronicles XXXIX": (
        "2027-01-01T00:32:08+00:00", "b7039489dea781ec789f6d27b404de4359bcd9a8",
        "1e0c44cb5d542f3be3415e6b8f03493416e8b6e795c6c21afe45f522d13628c0",
    ),
}


def bundled():
    """Return all public articles, regardless of the availability of dates."""
    data, stories, notes, expansions = source()
    data["days"] = {day: [] for day in data["days"]}
    entries = {}
    batches = {}
    for day, seed, row in stories:
        key = day.isoformat()[5:]
        label = notes[seed]
        batches.setdefault(label, {})[(seed, 1)] = row
        if seed in expansions:
            label, row = expansions[seed]
            batches.setdefault(label, {})[(seed, 2)] = row
        entries[seed] = (key, row, 2 if (seed, 2) in batches[label] else 1)
        data["days"][key].append(row)
    return data, entries, batches


def digest(records):
    """Bind the date to specific import identities, versions and public copy."""
    rows = sorted((seed, version, row) for (seed, version), row in records.items())
    payload = json.dumps(rows, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def dates(batches):
    """Unverified imports remain readable and never inherit the installation clock."""
    result = {}
    for label, records in batches.items():
        evidence = BATCHES.get(label)
        if not isinstance(evidence, tuple) or len(evidence) != 3:
            continue
        iso, sha, expected = evidence
        if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{40}", sha) or expected != digest(records):
            continue
        try:
            stamp = datetime.fromisoformat(iso)
        except (ValueError, TypeError):
            continue
        if stamp.tzinfo is not None:
            result.update(dict.fromkeys(records, stamp))
    return result
