from radar.auth.domain import User
from radar.auth.ports import UserRepository, PasswordHasher, TokenGenerator

class LoginUseCase:
    def __init__(self, user_repository: UserRepository, password_hasher: PasswordHasher, token_generator: TokenGenerator):
        self.user_repository = user_repository
        self.password_hasher = password_hasher
        self.token_generator = token_generator
        
    def execute(self, email: str, password: str) -> str:
        user = self.user_repository.get_user_by_email(email)
        
        if not user:
            raise ValueError("Email or password incorrect")
        
        if not self.password_hasher.verify_password(password, user.hashed_password):
            raise ValueError("Email or password incorrect")
        
        return self.token_generator.generate_token(user)