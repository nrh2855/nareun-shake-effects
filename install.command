#!/bin/zsh
set -eu

package_dir="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
effect_source_dir="$package_dir/Nareun Shake.localized"
title_source_dir="$package_dir/Nareun Text.localized"
effect_target_dir="$HOME/Movies/Motion Templates.localized/Effects.localized/Nareun Shake.localized"
title_target_dir="$HOME/Movies/Motion Templates.localized/Titles.localized/Nareun Text.localized"

cleanup_product_copies() {
    local target_dir="$1"
    shift
    local effect_name candidate candidate_name
    local -a effect_names=("$@")

    [[ -d "$target_dir" && ! -L "$target_dir" ]] || return 0
    for candidate in "$target_dir"/*(N); do
        [[ -d "$candidate" && ! -L "$candidate" ]] || continue
        candidate_name="${candidate:t}"
        for effect_name in "${effect_names[@]}"; do
            if [[ "$candidate_name" =~ "^${effect_name} copy( [0-9]+)?$" ]]; then
                /bin/rm -rf -- "$candidate"
                break
            fi
        done
    done
}

cleanup_effect_target() {
    local target_dir="$1"
    shift
    local -a effect_names=("$@")

    [[ -d "$target_dir" && ! -L "$target_dir" ]] || return 0
    local legacy_path="$target_dir/Stop Motion"
    if [[ -d "$legacy_path" && ! -L "$legacy_path" ]]; then
        /bin/rm -rf -- "$legacy_path"
    fi
    cleanup_product_copies "$target_dir" "${effect_names[@]}"
}

if [[ ! -d "/Applications/Final Cut Pro.app" && ! -d "/Applications/Final Cut Pro Creator Studio.app" ]]; then
	print -u2 "Final Cut Pro가 설치되어 있지 않습니다. Final Cut Pro를 먼저 설치해 주세요."
	exit 1
fi

if [[ ! -d "$effect_source_dir" || ! -d "$title_source_dir" ]]; then
    print -u2 "설치 패키지에 Nareun Shake 또는 Nareun Text 폴더가 없습니다. ZIP을 다시 풀어 주세요."
    exit 1
fi

expected_effects=(
	'Wave/Wave.moef'
	'Underwater Wobble/Underwater Wobble.moef'
	'Circular Ripple/Circular Ripple.moef'
	'Wave Stop Motion/Wave Stop Motion.moef'
	'Circular Ripple Stop Motion/Circular Ripple Stop Motion.moef'
	'Natural Shake/Natural Shake.moef'
    'Rotation Shake/Rotation Shake.moef'
    'Earthquake/Earthquake.moef'
    'Text Boil Stop Motion/Text Boil Stop Motion.moef'
    'Impact Punch/Impact Punch.moef'
    'Elastic Wobble/Elastic Wobble.moef'
    'Glitch Slice/Glitch Slice.moef'
    'Echo Trail/Echo Trail.moef'
    'Blur Reveal/Blur Reveal.moef'
    'Print Jitter/Print Jitter.moef'
)
expected_titles=(
    'Character Pop/Character Pop.moti'
)

for relative_path in "${expected_effects[@]}"; do
    if [[ ! -f "$effect_source_dir/$relative_path" ]]; then
        print -u2 "설치 패키지에 필수 효과가 없습니다: $relative_path"
        exit 1
    fi
done
for relative_path in "${expected_titles[@]}"; do
    if [[ ! -f "$title_source_dir/$relative_path" ]]; then
        print -u2 "설치 패키지에 필수 타이틀이 없습니다: $relative_path"
        exit 1
    fi
done

mkdir -p "${effect_target_dir:h}" "${title_target_dir:h}"
# Remove only known obsolete/test copies inside this product's own category.
# Unknown custom folders are preserved.
if [[ -d "$effect_target_dir" ]]; then
    cleanup_effect_target "$effect_target_dir" Wave 'Underwater Wobble' 'Circular Ripple' 'Wave Stop Motion' \
        'Circular Ripple Stop Motion' 'Natural Shake' 'Rotation Shake' Earthquake \
        'Text Boil Stop Motion' 'Impact Punch' 'Elastic Wobble' 'Glitch Slice' \
        'Echo Trail' 'Blur Reveal' 'Print Jitter'
fi
if [[ -d "$title_target_dir" ]]; then
    cleanup_product_copies "$title_target_dir" 'Character Pop'
fi
/usr/bin/ditto "$effect_source_dir" "$effect_target_dir"
/usr/bin/ditto "$title_source_dir" "$title_target_dir"

missing=()
for relative_path in "${expected_effects[@]}"; do
    if [[ ! -f "$effect_target_dir/$relative_path" ]] || ! /usr/bin/cmp -s "$effect_source_dir/$relative_path" "$effect_target_dir/$relative_path"; then
        missing+=("$relative_path (설치본 불일치)")
    fi
done
for relative_path in "${expected_titles[@]}"; do
    if [[ ! -f "$title_target_dir/$relative_path" ]] || ! /usr/bin/cmp -s "$title_source_dir/$relative_path" "$title_target_dir/$relative_path"; then
        missing+=("$relative_path (타이틀 설치본 불일치)")
    fi
done

if (( ${#missing[@]} > 0 )); then
	print -u2 "설치 확인 실패:"
	print -u2 -l -- $missing
	exit 1
fi

print "Nareun Shake 효과 ${#expected_effects[@]}종과 Nareun Text 타이틀 ${#expected_titles[@]}종을 설치했습니다."
print "Final Cut Pro가 실행 중이었다면 다시 실행해 주세요."
