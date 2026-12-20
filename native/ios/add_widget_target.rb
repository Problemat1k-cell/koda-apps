require 'xcodeproj'

project_path = 'ios/App/App.xcodeproj'
project = Xcodeproj::Project.open(project_path)
app_target = project.targets.find { |t| t.name == 'App' }
raise 'App target not found' unless app_target

# Attach App Group entitlement to main App target
app_target.build_configurations.each do |cfg|
  cfg.build_settings['CODE_SIGN_ENTITLEMENTS'] = 'App/App.entitlements'
  cfg.build_settings['IPHONEOS_DEPLOYMENT_TARGET'] = '15.0'
end

# Skip if already added
existing = project.targets.find { |t| t.name == 'KodaWidgetsExtension' }
if existing
  project.save
  puts 'KodaWidgetsExtension target already exists.'
  exit 0
end

# Create KodaWidgets group & add files
widgets_group = project.main_group.new_group('KodaWidgets', 'KodaWidgets')
swift_ref = widgets_group.new_file('KodaWidgets.swift')
widgets_group.new_file('Info.plist')
widgets_group.new_file('KodaWidgets.entitlements')

# Create native iOS WidgetKit App Extension target
ext_target = project.new_target(:app_extension, 'KodaWidgetsExtension', :ios, '15.0', nil, :swift)
ext_target.add_file_references([swift_ref])
ext_target.add_system_framework('WidgetKit')
ext_target.add_system_framework('SwiftUI')
ext_target.add_system_framework('Security')

ext_target.build_configurations.each do |cfg|
  s = cfg.build_settings
  s['PRODUCT_BUNDLE_IDENTIFIER'] = 'com.koda.music.widgets'
  s['PRODUCT_NAME'] = '$(TARGET_NAME)'
  s['INFOPLIST_FILE'] = 'KodaWidgets/Info.plist'
  s['CODE_SIGN_ENTITLEMENTS'] = 'KodaWidgets/KodaWidgets.entitlements'
  s['GENERATE_INFOPLIST_FILE'] = 'NO'
  s['SWIFT_VERSION'] = '5.0'
  s['IPHONEOS_DEPLOYMENT_TARGET'] = '15.0'
  s['APPLICATION_EXTENSION_API_ONLY'] = 'YES'
  s['MARKETING_VERSION'] = '1.3.4'
  s['CURRENT_PROJECT_VERSION'] = '1'
  s['TARGETED_DEVICE_FAMILY'] = '1,2'
  s['SKIP_INSTALL'] = 'YES'
  s['CODE_SIGNING_ALLOWED'] = 'NO'
  s['CODE_SIGNING_REQUIRED'] = 'NO'
  s['CODE_SIGN_IDENTITY'] = ''
  s['LD_RUNPATH_SEARCH_PATHS'] = '$(inherited) @executable_path/Frameworks @executable_path/../../Frameworks'
end

# Add dependency and Embed Foundation Extensions build phase inside App.app/PlugIns
app_target.add_dependency(ext_target)
embed_phase = app_target.new_copy_files_build_phase('Embed Foundation Extensions')
embed_phase.dst_subfolder_spec = '13'
embed_phase.dst_path = ''
build_file = embed_phase.add_file_reference(ext_target.product_reference)
build_file.settings = { 'ATTRIBUTES' => ['RemoveHeadersOnCopy'] }

project.save
puts 'Successfully added KodaWidgetsExtension target to App.xcodeproj!'
