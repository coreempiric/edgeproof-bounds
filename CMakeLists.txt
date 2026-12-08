# SPDX-License-Identifier: Apache-2.0
cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(edgeproof_bounds)

set(NO_THREADSAFE_STATICS $<TARGET_PROPERTY:compiler-cpp,no_threadsafe_statics>)
zephyr_compile_options($<$<COMPILE_LANGUAGE:CXX>:${NO_THREADSAFE_STATICS}>)

target_sources(app PRIVATE
  src/main.c
  src/gate.c
  src/scenario.c
  src/app_state.c
  src/http.c
  src/model_runner.cpp
  src/model_data.c
)

target_include_directories(app PRIVATE src)

# ROM_SECTIONS (not SECTIONS): on STM32H7, snippets-sections.ld is included
# *after* DTCM, so a SECTIONS hook leaves the HTTP resource table as an
# orphan FLASH segment and aliases __dtcm_data_load_start to that table
# when DTCM .data is empty. ROM_SECTIONS sits with the other ROM iterables.
zephyr_linker_sources(ROM_SECTIONS linker/sections-rom.ld)
# Also register the section with the CMake linker (used on some platforms).
zephyr_linker_section(NAME http_resource_desc_mbv_http KVMA RAM_REGION GROUP RODATA_REGION)

set(gen_dir ${ZEPHYR_BINARY_DIR}/include/generated/)
set(web_dir ${CMAKE_CURRENT_SOURCE_DIR}/sim/static)
set(baked_dir ${CMAKE_CURRENT_SOURCE_DIR}/generated)

generate_inc_file_for_target(app
  ${web_dir}/index.html
  ${gen_dir}/index.html.gz.inc
  --gzip
)
generate_inc_file_for_target(app
  ${web_dir}/styles.css
  ${gen_dir}/styles.css.gz.inc
  --gzip
)
generate_inc_file_for_target(app
  ${web_dir}/app.js
  ${gen_dir}/app.js.gz.inc
  --gzip
)
generate_inc_file_for_target(app
  ${baked_dir}/verification.json
  ${gen_dir}/verification.json.gz.inc
  --gzip
)
