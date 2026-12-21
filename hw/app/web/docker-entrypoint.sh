#!/bin/sh
set -eu

npm run migrate
npm run seed
exec npm start
