%% SPDX-License-Identifier: Apache-2.0
-module(knytos_application_counter).
-behaviour(gen_server).
-export([start_link/2, init/1, handle_call/3, handle_cast/2, handle_info/2,
         terminate/2, code_change/3]).

start_link(Initial, Observer) ->
    gen_server:start_link({local, ?MODULE}, ?MODULE, {Initial, Observer}, []).

init({Initial, Observer}) ->
    process_flag(trap_exit, true),
    {ok, knytos_application_demo} = application:get_application(),
    {ok, Initial} = application:get_env(initial),
    Timer = erlang:send_after(60000, self(), unused_timer),
    Observer ! {application_counter_ready, self(), Initial, Timer},
    {ok, {Initial, Observer, Timer}}.

handle_call({add, N}, _From, {Value, Observer, Timer}) ->
    New = Value + N,
    {reply, New, {New, Observer, Timer}};
handle_call(get, _From, {Value, _, _} = State) -> {reply, Value, State}.

handle_cast(_Message, State) -> {noreply, State}.
handle_info(_Message, State) -> {noreply, State}.
terminate(shutdown, {Value, Observer, _}) ->
    Observer ! {application_counter_terminated, self(), Value},
    ok.
code_change(_Old, State, _Extra) -> {ok, State}.
