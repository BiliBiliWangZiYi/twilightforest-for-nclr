"""Regenerates every structure and pool, in the order that matters.

`gen_procedural` writes a placeholder for the two structures that are rebuilt
from real templates, so those run after it and overwrite the template file.
"""
import fix_predicates
import gen_castle_dungeon
import gen_courtyard
import gen_darktower
import gen_hedge_maze
import gen_labyrinth
import gen_pools
import gen_procedural
import gen_stronghold


def main():
    print('== pools ==')
    gen_pools.main()
    print('== baked geometry ==')
    gen_procedural.main()
    print('== template assemblies ==')
    gen_courtyard.main()
    gen_hedge_maze.main()
    gen_labyrinth.main()
    gen_stronghold.main()
    gen_darktower.main()
    gen_castle_dungeon.main()
    fix_predicates.main()


if __name__ == '__main__':
    main()
