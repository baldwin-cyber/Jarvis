"""{{proje_adi}} - basit Pygame platformer iskeleti.

Calistirmak icin:  python main.py
"""
import pygame
import sys

WIDTH, HEIGHT = 800, 450
FPS = 60
GRAVITY = 0.6
JUMP = -11

BLACK = (13, 16, 24)
GREEN = (61, 220, 132)
BLUE = (79, 214, 255)


class Player:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.vy = 0
        self.on_ground = False
        self.rect = pygame.Rect(x, y, 28, 38)

    def update(self, keys, platforms):
        if keys[pygame.K_LEFT]:
            self.x -= 4
        if keys[pygame.K_RIGHT]:
            self.x += 4
        if keys[pygame.K_SPACE] and self.on_ground:
            self.vy = JUMP
        self.vy += GRAVITY
        self.y += self.vy
        self.on_ground = False
        for p in platforms:
            if self.rect.colliderect(p) and self.vy >= 0:
                self.y = p.top - self.rect.height
                self.vy = 0
                self.on_ground = True
        self.x = max(0, min(WIDTH - self.rect.width, self.x))
        self.rect.topleft = (self.x, self.y)


def main():
    pygame.init()
    screen = pygame.display.set_mode((WIDTH, HEIGHT))
    pygame.display.set_caption("{{proje_adi}}")
    clock = pygame.time.Clock()

    platforms = [pygame.Rect(0, HEIGHT - 60, WIDTH, 60),
                 pygame.Rect(200, 300, 160, 18),
                 pygame.Rect(470, 220, 140, 18)]
    player = Player(60, HEIGHT - 100)

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
        keys = pygame.key.get_pressed()
        player.update(keys, platforms)

        screen.fill(BLACK)
        for p in platforms:
            pygame.draw.rect(screen, GREEN, p)
        pygame.draw.rect(screen, BLUE, player.rect)
        pygame.display.flip()
        clock.tick(FPS)


if __name__ == "__main__":
    main()
