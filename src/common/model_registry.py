"""Register the five ORM models on the shared metadata for schema tooling."""

from src.common.database import Base as Base
from src.modules.auth.models import UserModel as UserModel
from src.modules.catalog.models import VenueModel as VenueModel
from src.modules.matching.models import MatchingRequestModel as MatchingRequestModel
from src.modules.sessions.models import ParticipationModel as ParticipationModel
from src.modules.sessions.models import SessionModel as SessionModel
